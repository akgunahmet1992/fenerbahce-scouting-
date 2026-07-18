"""WP2.6 — KAPI: tüm v2 metrikleri + kombinasyonları TEK tabloda baseline'larla
kıyaslar. Şampiyon TUNE (2024→2025) çiftinde seçilir; TEST (2025→2026) yalnız
raporlanır (test-yılı tuning = sızıntı, YASAK). Çıktılar:
- analytics/output/kapi_karari.md   (insan/Fable incelemesi için)
- analytics/output/model_config.json (S15 scout_report_v2 kalite eksenini buradan okur)
- analytics/output/m_v2_panel.csv   (birleşik oyuncu-sezon paneli)

=== OPUS/SONNET NOTU ===
- Yeni metrik eklersen: modülü m_<ad>.csv yazdır, buradaki METRIKLER/KOMBOLAR'a
  ekle. Şampiyon seçimi TUNE'da kalmalı — test'te seçim yapan kod YAZMA.
- BGP v1.5 baseline'ı yaklaşıktır (İlerletme ağırlığı ~0.001 ihmal edildi);
  referans 0.493 farklı paneldendi.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import BGP_COEF  # noqa: E402

METRIKLER = {
    "BASELINE ham rating (dk-agirlikli)": "rating_dk",
    "BASELINE piyasa degeri": "mv",
    "BASELINE BGP v1.5 (yaklasik)": "bgp_v15",
    "shrunk (WP2.1)": "rating_shrunk",
    "lig-koprusu rating (WP2.2)": "bridge_rating",
    "rakip-duzeltmeli (WP2.3)": "adj_rating",
    "yas beklenen-delta (WP2.4)": "yas_exp_delta",
    "RAPM (WP2.5)": "rapm90",
}
KOMBOLAR = {
    "K1: shrunk + rakip-duzeltme": ["rating_shrunk", "adj_rating"],
    "K2: K1 + lig-koprusu": ["rating_shrunk", "adj_rating", "bridge_rating"],
    "K3: K1 + RAPM": ["rating_shrunk", "adj_rating", "rapm90"],
    "K4: hepsi": ["rating_shrunk", "adj_rating", "bridge_rating",
                  "rapm90", "yas_exp_delta"],
}


def run(engine, quick: bool = False) -> dict:
    pm = panel.load_player_matches(engine)
    ps = panel.player_seasons(pm)
    ps = ps.merge(panel.load_v1(engine), on=["player_id", "season_end"], how="left")
    for ad in ("shrunk", "bridge", "opponent_adj", "aging", "rapm"):
        m = panel.load_metric(ad)
        if m is not None:
            ps = ps.merge(m, on=["player_id", "season_end"], how="left")
    if "v1_rating" in ps.columns:
        ps["bgp_v15"] = (BGP_COEF.get("bias", 0.0)
                         + BGP_COEF.get("rating", 0.0) * ps["v1_rating"])
    panel.save_metric("v2_panel", ps)

    pairs = panel.season_pairs(ps)
    tune, test = pairs.get(2024), pairs.get(2025)
    if tune is None or test is None or len(tune) < 50 or len(test) < 50:
        return {"ok": True, "skipped": True,
                "not": "tune (2024->2025) / test (2025->2026) ciftleri yetersiz — "
                       "tam veri gelince tekrar kosulur"}

    rows = []  # (ad, kolon, tune_r, tune_n, test_r, test_n)
    for ad, col in METRIKLER.items():
        if col not in tune.columns:
            rows.append((ad, col, float("nan"), 0, float("nan"), 0))
            continue
        rt, nt = panel.pearson(tune[col], tune["hedef"])
        rs, ns = panel.pearson(test[col], test["hedef"])
        rows.append((ad, col, rt, nt, rs, ns))

    combo_rows, combo_models = [], {}
    for ad, cols in KOMBOLAR.items():
        cols = [c for c in cols if c in tune.columns]
        tr = tune.dropna(subset=cols + ["hedef"])
        te = test.dropna(subset=cols + ["hedef"])
        if len(cols) < 2 or len(tr) < 50 or len(te) < 50:
            continue
        A = np.column_stack([np.ones(len(tr))] + [tr[c].to_numpy(float) for c in cols])
        w, *_ = np.linalg.lstsq(A, tr["hedef"].to_numpy(float), rcond=None)

        def pred(df, w=w, cols=cols):
            return w[0] + sum(w[i + 1] * df[c] for i, c in enumerate(cols))

        rt, nt = panel.pearson(pred(tr), tr["hedef"])
        rs, ns = panel.pearson(pred(te), te["hedef"])
        combo_rows.append((ad, "+".join(cols), rt, nt, rs, ns))
        combo_models[ad] = {"kolonlar": cols, "agirliklar": [float(x) for x in w]}

    # sampiyon TUNE'da secilir (baseline'lar haric); karar TEST kiyasi
    adaylar = ([r for r in rows if not r[0].startswith("BASELINE") and r[2] == r[2]]
               + [r for r in combo_rows if r[2] == r[2]])
    baseline_test = max((r[4] for r in rows
                         if r[0].startswith("BASELINE") and r[4] == r[4]),
                        default=float("nan"))
    karar: dict = {"gecti": False, "sampiyon": None}
    if adaylar and baseline_test == baseline_test:
        champ = max(adaylar, key=lambda r: r[2])
        karar = {"sampiyon": champ[0], "tune_r": round(champ[2], 4),
                 "test_r": round(champ[4], 4) if champ[4] == champ[4] else None,
                 "baseline_test_r": round(baseline_test, 4),
                 "gecti": bool(champ[4] == champ[4] and champ[4] > baseline_test)}

    mc = {"karar": karar, "kombolar": combo_models}
    if karar.get("gecti"):
        ad = karar["sampiyon"]
        if ad in combo_models:
            mc["kalite_ekseni"] = {"tip": "combo", "ad": ad, **combo_models[ad]}
        else:
            col = next(c for a, c, *_ in rows if a == ad)
            mc["kalite_ekseni"] = {"tip": "metric", "ad": ad,
                                   "kolonlar": [col], "agirliklar": [0.0, 1.0]}
    else:
        mc["kalite_ekseni"] = {"tip": "metric",
                               "ad": "ham rating (fallback — kapi gecilemedi)",
                               "kolonlar": ["rating_dk"], "agirliklar": [0.0, 1.0]}
    panel.OUT.mkdir(parents=True, exist_ok=True)
    (panel.OUT / "model_config.json").write_text(
        json.dumps(mc, indent=2, ensure_ascii=False), encoding="utf-8")

    def fmt(r):
        t = f"{r[2]:.4f}" if r[2] == r[2] else "  -  "
        s_ = f"{r[4]:.4f}" if r[4] == r[4] else "  -  "
        return f"| {r[0]:<38} | {t} (n={r[3]:>4}) | {s_} (n={r[5]:>4}) |"

    lines = ["# WP2.6 KAPI — validate_v2 karar tablosu", "",
             "Hedef: bir sonraki sezonun dk-agirlikli mac-rating'i (dis gercek).",
             "Tune = 2024->2025 (secim burada) | Test = 2025->2026 (yalniz rapor).",
             f"Tarihsel referans (players-tablosu paneli): ham 0.469, MV 0.320, BGP 0.493.",
             "", "| metrik | tune r | test r |", "|---|---|---|"]
    lines += [fmt(r) for r in rows] + [fmt(r) for r in combo_rows]
    lines += ["", f"## KARAR: {'GECTI' if karar.get('gecti') else 'GECEMEDI'}",
              f"- sampiyon (tune'da secildi): {karar.get('sampiyon')}",
              f"- test r = {karar.get('test_r')} vs en iyi baseline test r = "
              f"{karar.get('baseline_test_r')}",
              "- kalite ekseni model_config.json'a yazildi (S15 bunu okur).",
              "- Bu dosya Fable ile incelenecek; BLUEPRINT §H'ye karar oradan islenir."]
    panel.write_report("kapi_karari.md", "\n".join(lines))
    panel.s(f"  KAPI: {'GECTI' if karar.get('gecti') else 'GECEMEDI'} "
            f"(sampiyon: {karar.get('sampiyon')})")
    return {"ok": True, "not": "karar: analytics/output/kapi_karari.md"}
