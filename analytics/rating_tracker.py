"""v2.1 — FIFA-tarzı dinamik rating tarihçesi (S14B).

Her koşuda (özellikle --haftalik): kalite ekseni → mevki-içi yüzdelik →
0-100 ölçek → EMA yumuşatma (0.8·eski + 0.2·yeni) → player_rating_history
upsert + haftalık delta (↑/↓). Tek maçlık patlama +10 sıçratmaz (EMA).

=== OPUS/SONNET NOTU ===
- OYNANABILIR: EMA_ESKI (yumuşatma), TABAN/ARALIK (ölçek hissi).
- Ölçek: yüzdelik 0 → 45, yüzdelik 100 → 93 (FIFA hissi; vasat ~69).
- Aynı hafta ikinci koşu idempotent (PK player_id+week_date upsert; delta
  bir ÖNCEKİ haftaya göre hesaplandığı için değişmez).
"""
from __future__ import annotations

import json
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402

EMA_ESKI = 0.8
TABAN, ARALIK = 45.0, 48.0  # yuzdelik 0 -> 45, 100 -> 93


def run(engine, quick: bool = False) -> dict:
    from sqlalchemy import text

    from scouting.scout_report_v2 import _kalite
    ps = panel.load_metric("v2_panel")
    if ps is None or ps.empty:
        return {"ok": True, "skipped": True, "not": "m_v2_panel.csv yok — S9 once"}
    mc_path = panel.OUT / "model_config.json"
    mc = json.loads(mc_path.read_text(encoding="utf-8")) if mc_path.exists() else {}
    son_sezon = int(ps["season_end"].max())
    cur = ps[(ps["season_end"] == son_sezon)
             & (ps["dk"] >= (90 if quick else 450))].copy()
    if panel.yetersiz(len(cur), 30 if quick else 300, "rating_tracker: oyuncu"):
        return {"ok": True, "skipped": True, "not": "guncel sezon paneli kucuk"}

    kalite, ax = _kalite(cur, mc)
    cur["kalite"] = kalite
    pct = cur.groupby(cur["pos_group"].fillna("?"))["kalite"].rank(pct=True) * 100
    cur["guncel100"] = TABAN + ARALIK * pct / 100.0

    bugun = date.today()
    hafta = bugun - timedelta(days=bugun.weekday())  # pazartesi
    prev = pd.read_sql(
        "SELECT h.player_id, h.rating100 AS prev100 FROM player_rating_history h "
        "JOIN (SELECT player_id, MAX(week_date) mw FROM player_rating_history "
        "WHERE week_date < %(w)s GROUP BY player_id) x "
        "ON x.player_id = h.player_id AND x.mw = h.week_date",
        engine, params={"w": hafta})
    cur = cur.merge(prev, on="player_id", how="left")
    ema = EMA_ESKI * cur["prev100"] + (1 - EMA_ESKI) * cur["guncel100"]
    cur["yeni100"] = ema.fillna(cur["guncel100"])  # ilk hafta: direkt guncel
    cur["fark"] = (cur["yeni100"] - cur["prev100"]).fillna(0.0)

    recs = [{"player_id": int(r.player_id), "week_date": hafta,
             "rating100": round(float(r.yeni100), 2),
             "delta": round(float(r.fark), 2),
             "kaynak": str(ax.get("ad", "?"))[:40]}
            for r in cur.itertuples()]
    stmt = text(
        "INSERT INTO player_rating_history (player_id, week_date, rating100, "
        "delta, kaynak) VALUES (:player_id, :week_date, :rating100, :delta, "
        ":kaynak) ON DUPLICATE KEY UPDATE rating100=VALUES(rating100), "
        "delta=VALUES(delta), kaynak=VALUES(kaynak)")
    with engine.begin() as conn:
        for i in range(0, len(recs), 1000):
            conn.execute(stmt, recs[i:i + 1000])

    lines = [f"# v2.1 rating tarihcesi — hafta {hafta}",
             f"eksen: {ax.get('ad')} | {len(recs)} oyuncu | "
             f"olcek: yuzdelik 0->{TABAN:.0f}, 100->{TABAN + ARALIK:.0f} | "
             f"EMA {EMA_ESKI:.1f}/{1 - EMA_ESKI:.1f}", ""]
    hareket = cur[cur["prev100"].notna()]
    if len(hareket):
        lines.append("## Yukselenler (top 10)")
        for _, r in hareket.nlargest(10, "fark").iterrows():
            lines.append(f"- {r['name']}: {r['yeni100']:.1f} ({r['fark']:+.2f})")
        lines += ["", "## Dusenler (top 10)"]
        for _, r in hareket.nsmallest(10, "fark").iterrows():
            lines.append(f"- {r['name']}: {r['yeni100']:.1f} ({r['fark']:+.2f})")
    else:
        lines.append("Ilk hafta — delta 0; hareket sonraki haftalik kosuda gorunur.")
    panel.write_report("rating_tracker_report.md", "\n".join(lines))
    panel.s(f"  {len(recs)} oyuncu rating100 kaydedildi (hafta {hafta})")
    return {"ok": True, "not": f"{len(recs)} oyuncu, hafta {hafta} — "
                               "rapor: analytics/output/rating_tracker_report.md"}
