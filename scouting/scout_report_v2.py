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
YAN_KOLONLAR = ["ulasilabilirlik", "gelebilir", "rating100", "delta",
                "birincil_rol", "ikincil_rol",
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

    # v2.2 gelebilirlik + v2.3 attributes (varsa)
    ul = panel.load_metric("ulasilabilirlik")
    if ul is not None:
        cur = cur.merge(ul[["player_id", "ulasilabilirlik", "gelebilir",
                            "zaten_fener", "sebep"]], on="player_id", how="left")
    attr_df = panel.load_metric("attributes")
    attr_cols: list = []
    if attr_df is not None:
        attr_cols = [c for c in attr_df.columns
                     if c not in ("player_id", "season_end", "pos")]
        cur = cur.merge(attr_df.drop(columns=["season_end", "pos"],
                                     errors="ignore"),
                        on="player_id", how="left")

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
    gel = (out[out["gelebilir"] == 1] if "gelebilir" in out.columns
           else out.iloc[0:0])
    with pd.ExcelWriter(xlsx) as xw:
        out[kolonlar].to_excel(xw, sheet_name="Tum_Liste", index=False)
        gel[kolonlar].to_excel(xw, sheet_name="GELEBILIRLER", index=False)
        if attr_cols:
            out[["player_id", "name", "pos_group"]
                + [c for c in attr_cols if c in out.columns]].to_excel(
                xw, sheet_name="Attributes", index=False)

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
    if "gelebilir" in out.columns:
        panel.s(f"  GELEBILIR: {int(out['gelebilir'].fillna(0).sum())} oyuncu "
                "(Excel 'GELEBILIRLER' sayfasi; PDF kartlar bu havuzdan)")

    # --- PDF kartlar (profesyonel duzen: marka bandi + radar + bar + form) ---
    pdf_not = "PDF atlandi"
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        import numpy as np
        from matplotlib.backends.backend_pdf import PdfPages
        from matplotlib.patches import Rectangle

        from analytics import opponent_adjust
        adj = opponent_adjust.compute_adjusted(engine)
        pdf = OUTPUT / "scout_kartlar_v2.pdf"
        # kartlar GELEBILIR havuzundan (v2.2); havuz kucukse tam listeye dus
        kart_havuzu = gel if len(gel) >= 5 else out

        NAVY, GOLD = "#16244E", "#D9A400"
        INK, MUTED, BARBG = "#22304F", "#7B85A8", "#E3E6F0"
        RADAR_SAHA = [("Bitiricilik", "BIT"), ("Pas", "PAS"), ("Dribling", "DRB"),
                      ("Vizyon_SansYaratma", "VIZ"), ("Hava_Topu", "HAV"),
                      ("Top_Kapma", "KAP")]
        RADAR_GK = [("Kurtaris", "KUR"), ("Bire_Bir", "1v1"),
                    ("Ceza_Sahasi_Hakimiyeti", "CZA"), ("Ayak_Oyunu", "AYK")]

        with PdfPages(pdf) as pp:
            for sira, (_, r) in enumerate(kart_havuzu.head(15).iterrows(), 1):
                fig = plt.figure(figsize=(11.69, 8.27))  # A4 yatay
                fig.patch.set_facecolor("white")
                # ust marka bandi + altin cizgi
                fig.add_artist(Rectangle((0, 0.88), 1, 0.12,
                                         transform=fig.transFigure,
                                         facecolor=NAVY, edgecolor="none"))
                fig.add_artist(Rectangle((0, 0.874), 1, 0.006,
                                         transform=fig.transFigure,
                                         facecolor=GOLD, edgecolor="none"))
                fig.text(0.045, 0.945, str(r.get("name")), color="white",
                         fontsize=21, weight="bold", va="center")
                fig.text(0.045, 0.905,
                         f"#{sira}  -  {r.get('pos_group')}  -  "
                         f"{int(r.get('dk', 0))} dk  -  kalite yuzdeligi "
                         f"{r['kalite_pct']:.0f}",
                         color=GOLD, fontsize=10.5, va="center")
                fig.text(0.955, 0.968, "FB-SCOUT", color=GOLD, fontsize=9,
                         ha="right", va="center", family="monospace")
                if r.get("rating100") == r.get("rating100"):
                    d = r.get("delta") or 0
                    fig.text(0.955, 0.936, f"{r['rating100']:.1f}",
                             color="white", fontsize=24, weight="bold",
                             ha="right", va="center")
                    fig.text(0.955, 0.900,
                             f"haftalik {'+' if d >= 0 else ''}{d:.2f}",
                             color=GOLD, fontsize=9, ha="right", va="center")
                # sol sutun: kimlik satirlari (etiket + deger)
                sat = []
                if isinstance(r.get("birincil_rol"), str):
                    rol_txt = r["birincil_rol"].replace("_", " ")
                    if isinstance(r.get("ikincil_rol"), str):
                        rol_txt += "  /  " + r["ikincil_rol"].replace("_", " ")
                    sat.append(("ROL PROFILI (betimsel)", rol_txt))
                if r.get("mv") == r.get("mv") and r.get("mv") is not None:
                    sat.append(("PIYASA DEGERI", f"{float(r['mv']) / 1e6:.1f} M EUR"))
                if r.get("ulasilabilirlik") == r.get("ulasilabilirlik"):
                    sat.append(("UYGUNLUK", f"{int(r['ulasilabilirlik'])}/100"
                                + ("  -  GELEBILIR"
                                   if r.get("gelebilir") == 1 else "")))
                if r.get("stilfit_v2") == r.get("stilfit_v2"):
                    sat.append(("STILFIT (senaryo)", f"{r['stilfit_v2']:.2f}"))
                if r.get("puan_katkisi") == r.get("puan_katkisi"):
                    sat.append(("KAZANMA KATKISI (senaryo)",
                                f"{r['puan_katkisi']:+.1f} puan/sezon"))
                y = 0.82
                for k, v in sat:
                    fig.text(0.045, y, k, fontsize=7.5, color=MUTED)
                    fig.text(0.045, y - 0.026, str(v), fontsize=11, color=INK)
                    y -= 0.064
                # sol alt: attribute cubuklari (top 10)
                mevcut = sorted(
                    [(c, float(r[c])) for c in attr_cols
                     if c in r.index and r[c] == r[c]
                     and not c.startswith("SS_")],
                    key=lambda x: -x[1])[:10]
                if mevcut:
                    axB = fig.add_axes([0.10, 0.07, 0.33,
                                        max(0.14, y - 0.15)])
                    adlar = [m[0].replace("_", " ") for m in mevcut][::-1]
                    degerler = [m[1] for m in mevcut][::-1]
                    axB.barh(adlar, [100] * len(degerler), color=BARBG,
                             height=0.55)
                    axB.barh(adlar, degerler, height=0.55,
                             color=[GOLD if v >= 85 else "#8B94B3"
                                    for v in degerler])
                    axB.set_xlim(0, 113)
                    for sp in axB.spines.values():
                        sp.set_visible(False)
                    axB.tick_params(left=False, bottom=False,
                                    labelbottom=False, labelsize=8.5)
                    for i, v in enumerate(degerler):
                        axB.text(v + 2.5, i, f"{v:.0f}", va="center",
                                 fontsize=8, color=INK)
                    axB.set_title("ATTRIBUTE'LAR (1-100, mevki-ici yuzdelik)",
                                  fontsize=8, color=MUTED, loc="left")
                # sag ust: radar
                eksen = RADAR_GK if r.get("pos_group") == "GK" else RADAR_SAHA
                vals = [float(r[k]) if k in r.index and r[k] == r[k] else 0.0
                        for k, _ in eksen]
                if any(v > 0 for v in vals):
                    axR = fig.add_axes([0.55, 0.40, 0.29, 0.40], polar=True)
                    ang = np.linspace(0, 2 * np.pi, len(vals),
                                      endpoint=False).tolist()
                    kv, ka = vals + vals[:1], ang + ang[:1]
                    axR.plot(ka, kv, color=NAVY, lw=2)
                    axR.fill(ka, kv, color=GOLD, alpha=0.30)
                    axR.set_xticks(ang)
                    axR.set_xticklabels([e[1] for e in eksen], fontsize=9,
                                        color=INK)
                    axR.set_ylim(0, 100)
                    axR.set_yticks([33, 66])
                    axR.set_yticklabels([])
                    axR.grid(color=BARBG)
                    axR.spines["polar"].set_color(BARBG)
                # sag alt: form cizgisi (son 10 mac, duzeltilmis rating)
                g = adj[adj["player_id"] == r["player_id"]] \
                    .sort_values("match_date").tail(10)
                axF = fig.add_axes([0.56, 0.09, 0.37, 0.21])
                if len(g):
                    xs = list(range(1, len(g) + 1))
                    ys = g["adj_rating"].to_numpy(dtype=float)
                    axF.axhline(float(ys.mean()), color=BARBG, lw=1.2)
                    axF.plot(xs, ys, color=NAVY, lw=2, marker="o",
                             markersize=5, markerfacecolor=GOLD,
                             markeredgecolor=NAVY)
                    axF.set_ylim(min(5.4, float(ys.min()) - .2),
                                 max(8.6, float(ys.max()) + .2))
                    axF.set_xticks(xs)
                    axF.tick_params(labelsize=8)
                    for sp in ("top", "right"):
                        axF.spines[sp].set_visible(False)
                    for sp in ("left", "bottom"):
                        axF.spines[sp].set_color(BARBG)
                axF.set_title("SON MACLAR - duzeltilmis rating", fontsize=8,
                              color=MUTED, loc="left")
                # alt not
                fig.text(0.045, 0.022,
                         f"Eksen: {ax.get('ad')}  -  StilFit ve KazanmaKatkisi "
                         "senaryo tahminidir (nedensel degil)  -  FB-SCOUT",
                         fontsize=7.5, color=MUTED)
                pp.savefig(fig)
                plt.close(fig)
        pdf_not = f"PDF: {pdf}"
    except Exception as exc:  # noqa: BLE001 — PDF susleme; Excel asil cikti
        pdf_not = f"PDF uretilemedi (Excel gecerli): {exc}"
    panel.s(f"  {pdf_not}")
    return {"ok": True,
            "not": f"Excel: {xlsx} | {pdf_not} | eksen: {ax.get('ad')} | "
                   f"elit: {'; '.join(elit_notlari)}"}
