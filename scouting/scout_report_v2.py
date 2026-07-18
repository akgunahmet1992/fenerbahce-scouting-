"""WP4.2 — scout report v2: kalite/sıralama ekseni = WP2.6 KAPISINI GEÇEN
metrik (analytics/output/model_config.json). v1 (scout_report.py) DEĞİŞMEZ,
dosya silinmez. Çıktılar: scouting/output/scout_report_v2.xlsx +
scout_kartlar_v2.pdf (top-15, form eğrili).

=== OPUS/SONNET NOTU ===
- Kalite ekseni model_config.json'dan okunur — burada eksen SEÇME/uydurma.
- StilFit_v2 + KazanmaKatkisi YAN YANA yan-bilgi kolonlarıdır; tek "konsensüs"
  sayısı üretme (BLUEPRINT §D emri).
- Elit doğrulama: yaş filtresiz koşuda Rodri/Kane üst dilimde olmalı.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from analytics import panel  # noqa: E402

OUTPUT = ROOT / "scouting" / "output"
YAN_KOLONLAR = ["rating100", "delta", "birincil_rol", "ikincil_rol",
                "rating_shrunk", "adj_rating", "bridge_rating", "rapm90",
                "yas_exp_delta", "stilfit_v2", "puan_katkisi", "mv"]


def _kalite(cur: pd.DataFrame, mc: dict):
    ax = (mc or {}).get("kalite_ekseni") or {}
    cols = ax.get("kolonlar", ["rating_dk"])
    w = ax.get("agirliklar", [0.0, 1.0])
    if any(c not in cur.columns for c in cols) or len(w) != len(cols) + 1:
        return cur["rating_dk"], {"ad": "ham rating (eksen kolonu eksik — fallback)"}
    v = pd.Series(float(w[0]), index=cur.index)
    for i, c in enumerate(cols):
        v = v + float(w[i + 1]) * cur[c]
    return v, ax


def run(engine, quick: bool = False) -> dict:
    mc_path = panel.OUT / "model_config.json"
    mc = json.loads(mc_path.read_text(encoding="utf-8")) if mc_path.exists() else {}
    ps = panel.load_metric("v2_panel")
    if ps is None or ps.empty:
        return {"ok": True, "skipped": True, "not": "m_v2_panel.csv yok — S9 once"}
    son_sezon = int(ps["season_end"].max())
    cur = ps[(ps["season_end"] == son_sezon)
             & (ps["dk"] >= (90 if quick else 450))].copy()
    if panel.yetersiz(len(cur), 30 if quick else 300, "scout_v2: guncel oyuncu"):
        return {"ok": True, "skipped": True, "not": "guncel sezon paneli kucuk"}

    for ad, kol in (("player_fit", "stilfit_v2"), ("win_contrib", "puan_katkisi")):
        m = panel.load_metric(ad)
        if m is not None and kol in m.columns:
            son_m = m.sort_values("season_end").groupby("player_id").tail(1)
            cur = cur.merge(son_m[["player_id", kol]], on="player_id", how="left")

    # v2.1: FM rolleri (m_roles.csv) + FIFA-tarzi rating tarihcesi (DB)
    roller = panel.load_metric("roles")
    if roller is not None:
        son_r = roller.sort_values("season_end").groupby("player_id").tail(1)
        cur = cur.merge(son_r[["player_id", "birincil_rol", "ikincil_rol"]],
                        on="player_id", how="left")
    try:
        prh = pd.read_sql(
            "SELECT h.player_id, h.rating100, h.delta FROM player_rating_history h "
            "JOIN (SELECT player_id, MAX(week_date) mw FROM player_rating_history "
            "GROUP BY player_id) x ON x.player_id = h.player_id AND x.mw = h.week_date",
            engine)
        cur = cur.merge(prh, on="player_id", how="left")
    except Exception:  # noqa: BLE001 — tablo bos/yoksa rapor yine calisir
        pass

    kalite, ax = _kalite(cur, mc)
    cur["kalite_v2"] = kalite
    cur["kalite_pct"] = cur.groupby(cur["pos_group"].fillna("?"))["kalite_v2"] \
        .transform(lambda x: x.rank(pct=True) * 100)
    out = cur.sort_values("kalite_v2", ascending=False)

    OUTPUT.mkdir(parents=True, exist_ok=True)
    kolonlar = ["player_id", "name", "pos", "pos_group", "lig", "dk",
                "rating_dk", "kalite_v2", "kalite_pct"] + \
               [c for c in YAN_KOLONLAR if c in out.columns]
    xlsx = OUTPUT / "scout_report_v2.xlsx"
    out[kolonlar].to_excel(xlsx, index=False)

    elit_notlari = []
    for isim in ("Rodri", "Kane"):
        hit = out[out["name"].fillna("").str.contains(isim, case=False)]
        if len(hit):
            pct = float(hit["kalite_pct"].max())
            elit_notlari.append(f"{isim}: yuzdelik {pct:.0f} "
                                f"({'OK' if pct >= 90 else 'DUSUK — INCELE'})")
        else:
            elit_notlari.append(f"{isim}: panelde yok (ligi cekilmedi/az dk)")
    for t in elit_notlari:
        panel.s(f"  elit kontrol: {t}")

    pdf_not = "PDF atlandi"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.backends.backend_pdf import PdfPages

        from analytics import opponent_adjust
        adj = opponent_adjust.compute_adjusted(engine)
        pdf = OUTPUT / "scout_kartlar_v2.pdf"
        with PdfPages(pdf) as pp:
            for _, r in out.head(15).iterrows():
                fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4))
                a1.axis("off")
                sat = [str(r.get("name")),
                       f"mevki: {r.get('pos')} ({r.get('pos_group')})",
                       f"dk: {int(r.get('dk', 0))} | lig: {r.get('lig')}",
                       f"kalite_v2: {r['kalite_v2']:.3f} "
                       f"(mevki-ici yuzdelik {r['kalite_pct']:.0f})"]
                if r.get("rating100") == r.get("rating100"):
                    d = r.get("delta") or 0
                    sat.append(f"Rating100: {r['rating100']:.1f} "
                               f"({'+' if d >= 0 else ''}{d:.2f} haftalik)")
                if isinstance(r.get("birincil_rol"), str):
                    rol_txt = r["birincil_rol"]
                    if isinstance(r.get("ikincil_rol"), str):
                        rol_txt += f" / {r['ikincil_rol']}"
                    sat.append(f"Rol (betimsel): {rol_txt}")
                if r.get("stilfit_v2") == r.get("stilfit_v2"):
                    sat.append(f"StilFit_v2: {r['stilfit_v2']:.2f} "
                               "(senaryo tahmini — nedensel degil)")
                if r.get("puan_katkisi") == r.get("puan_katkisi"):
                    sat.append(f"KazanmaKatkisi: {r['puan_katkisi']:+.1f} puan/sezon "
                               "(senaryo tahmini — nedensel degil)")
                a1.text(0.02, 0.95, "\n".join(sat), va="top", fontsize=11)
                g = adj[adj["player_id"] == r["player_id"]] \
                    .sort_values("match_date").tail(10)
                if len(g):
                    a2.plot(range(1, len(g) + 1), g["adj_rating"].to_numpy(),
                            marker="o")
                    a2.set_title("son maclar — duzeltilmis rating")
                    a2.set_ylim(4, 10)
                fig.suptitle(f"Scout Karti v2 — eksen: {ax.get('ad')}")
                pp.savefig(fig)
                plt.close(fig)
        pdf_not = f"PDF: {pdf}"
    except Exception as exc:  # noqa: BLE001 — PDF susleme; Excel asil cikti
        pdf_not = f"PDF uretilemedi (Excel gecerli): {exc}"
    panel.s(f"  {pdf_not}")
    return {"ok": True,
            "not": f"Excel: {xlsx} | {pdf_not} | eksen: {ax.get('ad')} | "
                   f"elit: {'; '.join(elit_notlari)}"}
