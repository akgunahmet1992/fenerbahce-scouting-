"""WP2.6 — KAPI: tüm v2 metrikleri + kombinasyonları TEK tabloda baseline'larla
kıyaslar. Şampiyon TUNE (2024→2025) çiftinde seçilir; TEST (2025→2026) yalnız
raporlanır (test-yılı tuning = sızıntı, YASAK). Çıktılar:
- analytics/output/kapi_karari.md   (insan/Fable incelemesi için)
- analytics/output/model_config.json (S15 scout_report_v2 kalite eksenini buradan okur)
- analytics/output/m_v2_panel.csv   (birleşik oyuncu-sezon paneli)

=== OPUS/SONNET NOTU ===
- Yeni metrik eklersen: modülü m_<ad>.csv yazdır, buradaki METRIKLER/KOMBOLAR'a
  ekle. Şampiyon seçimi TUNE'da kalmalı — test'te seçim yapan kod YAZMA.
- ÜÇ KORUMA (2026-07-20, Fable eleştirisi): (1) PARSİMONİ — tune farkı
  tolerans içindeyse EN AZ bileşenli model kazanır (K2 vs shrunk farkı 0.0015 =
  gürültüydü); (2) BOOTSTRAP GA — şampiyon-baseline farkı istatistiksel
  anlamlı değilse kapı GEÇMEZ; (3) HİSTEREZİS — haftalık koşuda eksen
  zıplamasın diye mevcut şampiyon ancak net üstünlükle devrilir.
- MV baseline `mv_hist` (TM 1-yıl-önce) kullanır — güncel MV SIZINTIDIR.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import BGP_COEF  # noqa: E402

METRIKLER = {
    "BASELINE ham rating (dk-agirlikli)": "rating_dk",
    "BASELINE piyasa degeri (1y onceki)": "mv_hist",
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
PARSIMONI_TOLERANS = 0.002   # tune-r farki bu kadarsa "esdeger" -> az bilesenli kazanir
HISTEREZIS = 0.005           # mevcut sampiyonu devirmek icin gereken test-r ustunlugu
BOOTSTRAP_N = 1000


def _bootstrap_ci(pred_c, pred_b, hedef, n: int = BOOTSTRAP_N, seed: int = 42):
    """(sampiyon_r - baseline_r) farkina %95 guven araligi; oyuncu-bazli
    yeniden ornekleme. Yetersiz eslesmede None."""
    d = pd.concat([pd.Series(np.asarray(pred_c, dtype=float)).reset_index(drop=True),
                   pd.Series(np.asarray(pred_b, dtype=float)).reset_index(drop=True),
                   pd.Series(np.asarray(hedef, dtype=float)).reset_index(drop=True)],
                  axis=1).dropna()
    if len(d) < 50:
        return None
    c = d.iloc[:, 0].to_numpy()
    b = d.iloc[:, 1].to_numpy()
    h = d.iloc[:, 2].to_numpy()
    rng = np.random.default_rng(seed)
    farklar = []
    for _ in range(n):
        ix = rng.integers(0, len(d), len(d))
        hh = h[ix]
        if hh.std() == 0:
            continue
        rc = np.corrcoef(c[ix], hh)[0, 1]
        rb = np.corrcoef(b[ix], hh)[0, 1]
        if rc == rc and rb == rb:
            farklar.append(rc - rb)
    if len(farklar) < 100:
        return None
    return float(np.percentile(farklar, 2.5)), float(np.percentile(farklar, 97.5))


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

    pairs = panel.season_pairs(ps, hedef_min_dk=900)  # yarim sezon hedef gurultusu at
    tune, test = pairs.get(2024), pairs.get(2025)
    if tune is None or test is None or len(tune) < 50 or len(test) < 50:
        return {"ok": True, "skipped": True,
                "not": "tune (2024->2025) / test (2025->2026) ciftleri yetersiz — "
                       "tam veri gelince tekrar kosulur"}

    test_pred: dict = {}   # ad -> test tahmin serisi (bootstrap icin)
    bilesen: dict = {}     # ad -> bilesen sayisi (parsimoni icin)
    rows = []              # (ad, kolon, tune_r, tune_n, test_r, test_n)
    for ad, col in METRIKLER.items():
        if col not in tune.columns:
            rows.append((ad, col, float("nan"), 0, float("nan"), 0))
            continue
        rt, nt = panel.pearson(tune[col], tune["hedef"])
        rs, ns = panel.pearson(test[col], test["hedef"])
        rows.append((ad, col, rt, nt, rs, ns))
        test_pred[ad] = test[col]
        bilesen[ad] = 1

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
        test_pred[ad] = pred(test)
        bilesen[ad] = len(cols)

    # --- sampiyon TUNE'da secilir; baseline'lar aday DEGIL ---
    adaylar = ([r for r in rows if not r[0].startswith("BASELINE") and r[2] == r[2]]
               + [r for r in combo_rows if r[2] == r[2]])
    base_rows = [r for r in rows if r[0].startswith("BASELINE") and r[4] == r[4]]
    base_row = max(base_rows, key=lambda r: r[4]) if base_rows else None
    baseline_test = base_row[4] if base_row else float("nan")

    karar: dict = {"gecti": False, "sampiyon": None}
    champ = None
    parsimoni_not = ""
    if adaylar and base_row is not None:
        en_iyi_tune = max(r[2] for r in adaylar)
        esdeger = [r for r in adaylar if r[2] >= en_iyi_tune - PARSIMONI_TOLERANS]
        # PARSIMONI: esdegerler arasindan EN AZ bilesenli (esitlikte tune-r yuksek)
        champ = min(esdeger, key=lambda r: (bilesen.get(r[0], 9), -r[2]))
        en_iyi = max(esdeger, key=lambda r: r[2])
        if champ[0] != en_iyi[0]:
            parsimoni_not = (
                f"PARSIMONI: '{en_iyi[0]}' tune {en_iyi[2]:.4f} ile en yuksekti ama "
                f"'{champ[0]}' ({champ[2]:.4f}, {bilesen.get(champ[0])} bilesen) "
                f"tolerans ({PARSIMONI_TOLERANS}) icinde ve daha basit -> BASIT olan secildi.")

    # --- bootstrap guven araligi: fark istatistiksel anlamli mi? ---
    ci = None
    if champ is not None and base_row is not None:
        ci = _bootstrap_ci(test_pred.get(champ[0]), test_pred.get(base_row[0]),
                           test["hedef"])

    if champ is not None:
        ham_ustun = bool(champ[4] == champ[4] and champ[4] > baseline_test)
        gecti = bool(ham_ustun and (ci is None or ci[0] > 0))
        karar = {"sampiyon": champ[0], "tune_r": round(champ[2], 4),
                 "test_r": round(champ[4], 4) if champ[4] == champ[4] else None,
                 "baseline_ad": base_row[0], "baseline_test_r": round(baseline_test, 4),
                 "bilesen": bilesen.get(champ[0]),
                 "ga_alt": round(ci[0], 4) if ci else None,
                 "ga_ust": round(ci[1], 4) if ci else None,
                 "gecti": gecti}

    # --- HISTEREZIS: haftalik kosuda eksen zaplamasin ---
    hist_not = ""
    mc_path = panel.OUT / "model_config.json"
    onceki = {}
    if mc_path.exists():
        try:
            onceki = json.loads(mc_path.read_text(encoding="utf-8")).get("karar") or {}
        except Exception:  # noqa: BLE001
            onceki = {}
    onceki_ad, onceki_test = onceki.get("sampiyon"), onceki.get("test_r")
    if (karar.get("gecti") and onceki_ad and onceki_ad != karar.get("sampiyon")
            and isinstance(onceki_test, (int, float))
            and karar.get("test_r") is not None
            and karar["test_r"] <= onceki_test + HISTEREZIS):
        eski = next((r for r in rows + combo_rows if r[0] == onceki_ad), None)
        if eski is not None and eski[4] == eski[4]:
            hist_not = (f"HISTEREZIS: yeni aday '{karar['sampiyon']}' "
                        f"(test {karar['test_r']:.4f}), onceki sampiyon '{onceki_ad}' "
                        f"(test {onceki_test:.4f}) uzerine +{HISTEREZIS} esigini "
                        f"gecemedi -> ONCEKI SAMPIYON KORUNDU.")
            champ = eski
            karar["sampiyon"] = eski[0]
            karar["tune_r"] = round(eski[2], 4)
            karar["test_r"] = round(eski[4], 4)
            karar["bilesen"] = bilesen.get(eski[0])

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
    mc_path.write_text(json.dumps(mc, indent=2, ensure_ascii=False), encoding="utf-8")

    def fmt(r):
        t = f"{r[2]:.4f}" if r[2] == r[2] else "  -  "
        s_ = f"{r[4]:.4f}" if r[4] == r[4] else "  -  "
        yildiz = " *" if champ is not None and r[0] == champ[0] else ""
        return f"| {r[0]:<38}{yildiz} | {t} (n={r[3]:>4}) | {s_} (n={r[5]:>4}) |"

    lines = ["# WP2.6 KAPI — validate_v2 karar tablosu", "",
             "Hedef: bir sonraki sezonun dk-agirlikli mac-rating'i (dis gercek).",
             "Tune = 2024->2025 (secim burada) | Test = 2025->2026 (yalniz rapor).",
             "Hedef filtresi: hedef sezonda >= 900 dk (yarim/devam eden sezon gurultusu atildi).",
             "MV baseline = TM '1 yil onceki deger' (guncel MV SIZINTI olurdu).",
             "Tarihsel referans (players-tablosu paneli): ham 0.469, MV 0.320, BGP 0.493.",
             "", "| metrik (* = sampiyon) | tune r | test r |", "|---|---|---|"]
    lines += [fmt(r) for r in rows] + [fmt(r) for r in combo_rows]
    lines += ["", f"## KARAR: {'GECTI' if karar.get('gecti') else 'GECEMEDI'}",
              f"- sampiyon (tune'da secildi): {karar.get('sampiyon')} "
              f"({karar.get('bilesen')} bilesen)",
              f"- test r = {karar.get('test_r')} vs baseline "
              f"({karar.get('baseline_ad')}) test r = {karar.get('baseline_test_r')}"]
    if ci:
        anlamli = "ANLAMLI (GA alt siniri > 0)" if ci[0] > 0 else \
                  "ANLAMSIZ — fark gurultuden ayirt edilemiyor"
        lines.append(f"- fark %95 guven araligi: [{ci[0]:+.4f}, {ci[1]:+.4f}] -> {anlamli}")
    else:
        lines.append("- guven araligi hesaplanamadi (yetersiz eslesme) — karar ham kiyasa dayaniyor")
    if parsimoni_not:
        lines.append(f"- {parsimoni_not}")
    if hist_not:
        lines.append(f"- {hist_not}")
    lines += ["- kalite ekseni model_config.json'a yazildi (S15 bunu okur).",
              "- Bu dosya Fable ile incelenecek; BLUEPRINT §H'ye karar oradan islenir."]
    panel.write_report("kapi_karari.md", "\n".join(lines))
    ga_txt = f" GA=[{ci[0]:+.4f},{ci[1]:+.4f}]" if ci else ""
    panel.s(f"  KAPI: {'GECTI' if karar.get('gecti') else 'GECEMEDI'} "
            f"(sampiyon: {karar.get('sampiyon')}){ga_txt}")
    return {"ok": True, "not": "karar: analytics/output/kapi_karari.md"}
