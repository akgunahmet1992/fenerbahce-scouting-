"""v2.2 — Fener'e GELEBİLİRLİK puanı (S13B). *** BETİMSEL — kural bazlı ***

Amaç: scout listesinden ulaşılmaz yıldızları (Haaland tipi) ayıklayıp
"gerçekten gelebilecekler" listesini üretmek. Kurallar şeffaf ve elle
ayarlanabilir (aşağıdaki sabitler); tahmin modeli DEĞİL, KAPI'ya tabi değil.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: MV_TAVAN, ELIT_KULUP_PCT, AS_OYUNCU_DK_PAY ve puan bonusları.
- tm_* kolonu NULL olan oyuncu (Transfermarkt eşleşmesi yok) sözleşme/trend
  bonusu alamaz — dürüst davranış; raporda NULL oranı basılır.
- pandas read_sql yolunda LIKE daima %% (S12 dersi).
"""
from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import season_end_year  # noqa: E402

MV_TAVAN = 30_000_000        # bunun ustu: sert filtre (gelemez)
ELIT_KULUP_PCT = 85.0        # takim gucu yuzdeligi esigi
AS_OYUNCU_DK_PAY = 0.6       # elit kulupte bu payin ustunde oynayan = as oyuncu
MAX_YAS = 30                 # kullanici karari (2026-07-19): 30 ustu hedef OLMAZ


def run(engine, quick: bool = False) -> dict:
    ps = panel.load_metric("v2_panel")
    if ps is None or ps.empty:
        return {"ok": True, "skipped": True, "not": "m_v2_panel.csv yok — S9 once"}
    son_sezon = int(ps["season_end"].max())
    cur = ps[(ps["season_end"] == son_sezon)
             & (ps["dk"] >= (90 if quick else 450))].copy()
    if panel.yetersiz(len(cur), 30 if quick else 300, "ulasilabilirlik: oyuncu"):
        return {"ok": True, "skipped": True, "not": "panel kucuk"}

    # --- Transfermarkt/v1 verisi (oyuncu basina en guncel satir) ---
    v1 = pd.read_sql(
        "SELECT sofascore_id AS player_id, season_label, tm_contract_expiry, "
        "tm_market_value_eur, tm_value_trend_pct, market_value_eur "
        "FROM players", engine)
    v1["season_end"] = v1["season_label"].map(season_end_year)
    v1 = v1.sort_values("season_end").groupby("player_id").tail(1)
    cur = cur.merge(v1.drop(columns=["season_label", "season_end"]),
                    on="player_id", how="left")
    mv = pd.to_numeric(cur["tm_market_value_eur"], errors="coerce")
    if "mv" in cur.columns:
        mv = mv.fillna(pd.to_numeric(cur["mv"], errors="coerce"))
    mv = mv.fillna(pd.to_numeric(cur.get("market_value_eur"), errors="coerce"))
    cur["mv_kullanilan"] = mv

    # --- son takim + takim gucu + dk payi ---
    lt = pd.read_sql(
        "SELECT pm.player_id, pm.team_id, m.match_date FROM player_matches pm "
        "JOIN matches m ON m.match_id = pm.match_id "
        "WHERE pm.minutes_played > 0 AND m.status='finished'", engine)
    son_takim = (lt.sort_values("match_date").groupby("player_id")
                 .tail(1)[["player_id", "team_id"]])
    cur = cur.drop(columns=["team_id"], errors="ignore") \
             .merge(son_takim, on="player_id", how="left")

    fener_id = None
    f = pd.read_sql("SELECT team_id FROM teams_dim WHERE name LIKE '%%Fener%%'",
                    engine)
    if len(f):
        fener_id = int(f["team_id"].iloc[0])

    guc_pct: dict = {}
    fener_pct = 50.0
    tsf = panel.OUT / "team_strengths.csv"
    if tsf.exists():
        ts_ = pd.read_csv(tsf)
        ts_["guc"] = ts_["atak"] - ts_["savunma"]
        ts_["pct"] = ts_["guc"].rank(pct=True) * 100
        guc_pct = dict(zip(ts_["team_id"].astype(int), ts_["pct"]))
        if fener_id is not None and fener_id in guc_pct:
            fener_pct = float(guc_pct[fener_id])
    cur["kulup_pct"] = cur["team_id"].map(guc_pct)

    mt = pd.read_sql("SELECT home_team_id, away_team_id, season_label FROM matches "
                     "WHERE status='finished'", engine)
    mt["season_end"] = mt["season_label"].map(season_end_year)
    mt = mt[mt["season_end"] == son_sezon]
    cnt = pd.concat([mt["home_team_id"], mt["away_team_id"]]).value_counts()
    cur["dk_pay"] = cur["dk"] / (cur["team_id"].map(cnt) * 90.0)

    dob = pd.to_datetime(cur.get("dob"), errors="coerce")
    cur["yas"] = (pd.Timestamp(date.today()) - dob).dt.days / 365.25
    exp = pd.to_datetime(cur["tm_contract_expiry"], errors="coerce")
    cur["sozlesme_ay"] = (exp - pd.Timestamp(date.today())).dt.days / 30.44

    # --- puanlama (taban 50; seffaf bonuslar) ---
    puan = pd.Series(50.0, index=cur.index)
    soz = cur["sozlesme_ay"]
    puan += np.where(soz <= 6, 30, np.where(soz <= 12, 20, 0))
    puan += np.where(cur["mv_kullanilan"] <= 3e6, 25,
                     np.where(cur["mv_kullanilan"] <= 10e6, 15, 0))
    puan += np.where(cur["kulup_pct"].fillna(50) < fener_pct, 10, 0)
    puan += np.where(cur["dk_pay"].fillna(1.0) < 0.5, 10, 0)
    puan += np.where(pd.to_numeric(cur["tm_value_trend_pct"],
                                   errors="coerce") < 0, 5, 0)
    puan += np.where(cur["yas"] >= 30, 5, 0)
    puan -= np.where((cur["kulup_pct"].fillna(0) > ELIT_KULUP_PCT)
                     & (cur["yas"] < 24), 10, 0)

    sert_mv = cur["mv_kullanilan"] > MV_TAVAN
    sert_yas = cur["yas"] > MAX_YAS  # yas bilinmiyorsa (NaN) filtre uygulanmaz
    sert_elit = ((cur["kulup_pct"].fillna(0) > ELIT_KULUP_PCT)
                 & (cur["dk_pay"].fillna(0) > AS_OYUNCU_DK_PAY))
    cur["zaten_fener"] = ((cur["team_id"] == fener_id).astype(int)
                          if fener_id is not None else 0)
    cur["ulasilabilirlik"] = puan.clip(0, 100).round(0)
    cur["gelebilir"] = ((cur["ulasilabilirlik"] >= 50) & ~sert_mv & ~sert_yas
                        & ~sert_elit & (cur["zaten_fener"] == 0)).astype(int)
    cur["sebep"] = np.select(
        [cur["zaten_fener"] == 1, sert_mv, sert_yas, sert_elit],
        ["zaten Fener", "MV tavan ustu", f"{MAX_YAS} yas ustu",
         "elit kulup as oyuncusu"], default="")

    panel.save_metric("ulasilabilirlik",
                      cur[["player_id", "season_end", "ulasilabilirlik",
                           "gelebilir", "zaten_fener", "sebep"]])

    tm_null = float(cur["tm_contract_expiry"].isna().mean()) * 100
    n_gel = int(cur["gelebilir"].sum())
    lines = ["# v2.2 gelebilirlik raporu (BETIMSEL — kural bazli)", "",
             f"oyuncu: {len(cur)} | GELEBILIR: {n_gel} | zaten Fener: "
             f"{int(cur['zaten_fener'].sum())} | TM sozlesme NULL: %{tm_null:.0f}",
             f"Fener kulup-gucu yuzdeligi: {fener_pct:.0f} | "
             f"YAS SINIRI: <= {MAX_YAS} ({int(sert_yas.sum())} oyuncu elendi)", "",
             "## Goz kontrolu — unlu isimler DISARIDA mi?"]
    for ad in ("Haaland", "Rodri", "Kane", "Mbapp"):
        hit = cur[cur["name"].fillna("").str.contains(ad, case=False)]
        if len(hit):
            r = hit.iloc[0]
            durum = "GELEBILIR (!)" if r["gelebilir"] == 1 else \
                f"gelemez ({r['sebep'] or 'puan ' + str(int(r['ulasilabilirlik']))})"
            lines.append(f"- {r['name']}: {durum}")
        else:
            lines.append(f"- {ad}: panelde yok")
    # siralama LIG-NOTR: kucuk-lig sismesini onlemek icin kopru-rating (WP2.2)
    sirala = ("bridge_rating" if "bridge_rating" in cur.columns
              and cur["bridge_rating"].notna().any() else "rating_dk")
    lines += ["", f"## En iyi GELEBILIR 15 ({sirala} ile lig-notr siralama)"]
    gel = cur[cur["gelebilir"] == 1].nlargest(15, sirala)
    for _, r in gel.iterrows():
        mv_txt = (f"{r['mv_kullanilan'] / 1e6:.1f}M"
                  if r["mv_kullanilan"] == r["mv_kullanilan"] else "?")
        soz_txt = (f"{r['sozlesme_ay']:.0f} ay"
                   if r["sozlesme_ay"] == r["sozlesme_ay"] else "?")
        lines.append(f"- {r['name']} ({r['pos_group']}, lig {r['lig']}): "
                     f"{sirala} {r[sirala]:.2f} | MV {mv_txt} | "
                     f"sozlesme {soz_txt} | puan {int(r['ulasilabilirlik'])}")
    panel.write_report("ulasilabilirlik_report.md", "\n".join(lines))
    panel.s(f"  {n_gel}/{len(cur)} oyuncu GELEBILIR isaretlendi")
    return {"ok": True, "not": f"{n_gel} gelebilir — "
                               "rapor: analytics/output/ulasilabilirlik_report.md"}
