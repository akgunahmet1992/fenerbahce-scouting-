"""WP2.1 — empirical-Bayes shrinkage: az-dakikalı uç ratingleri mevki-grubu
ortalamasına çeker. shrunk = (n·x̄ + k·prior) / (n + k), n = dk/90.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: K_GRID. k SEÇİMİ 2024→2025 çiftinde; 2025→2026 SADECE test.
- Çıktı: analytics/output/m_shrunk.csv (player_id, season_end, rating_shrunk)
  + shrunk_report.md. validate_v2 (S9) csv'yi otomatik birleştirir.
- Hedef daima GELECEK sezon rating'i (dış gerçek) — değiştirme.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402

K_GRID = (3, 5, 8, 10, 15)


def run(engine, quick: bool = False) -> dict:
    pm = panel.load_player_matches(engine)
    ps = panel.player_seasons(pm)
    if panel.yetersiz(len(ps), 60 if quick else 500, "shrunk: oyuncu-sezon"):
        return {"ok": True, "skipped": True, "not": "yetersiz veri"}
    ps = ps[ps["rating_dk"].notna()].copy()
    ps["n_eff"] = ps["dk"] / 90.0
    grp = ps["pos_group"].fillna("BILINMIYOR")
    prior = ps.groupby([ps["season_end"], grp])["rating_dk"].transform("mean")
    prior = prior.fillna(ps["rating_dk"].mean())

    def shrunk(k):
        return (ps["n_eff"] * ps["rating_dk"] + k * prior) / (ps["n_eff"] + k)

    # k secimi: SADECE 2024->2025 tune cifti (genis panel: min 90 dk —
    # shrink tam da az-dakikalilar icin var).
    sonuc = []
    for k in K_GRID:
        tmp = ps.copy()
        tmp["rating_shrunk"] = shrunk(k)
        tune = panel.season_pairs(tmp, min_dk=90, hedef_min_dk=900).get(2024)
        if tune is None or len(tune) < 30:
            sonuc.append((k, float("nan"), 0))
            continue
        r, n = panel.pearson(tune["rating_shrunk"], tune["hedef"])
        sonuc.append((k, r, n))
    gecerli = [x for x in sonuc if x[1] == x[1]]
    if not gecerli:
        return {"ok": True, "skipped": True,
                "not": "tune cifti (2024->2025) yok — tam veride tekrar kosulacak"}
    best_k = max(gecerli, key=lambda x: x[1])[0]
    ps["rating_shrunk"] = shrunk(best_k)

    lines = ["# WP2.1 shrunk_metrics raporu", "",
             "k grid (tune 2024->2025 Pearson):"]
    for k, r, n in sonuc:
        lines.append(f"- k={k}: r={r:.4f} (n={n})" if r == r else f"- k={k}: yetersiz cift")
    lines.append(f"\n**secilen k = {best_k}**\n")

    test = panel.season_pairs(ps, min_dk=90, hedef_min_dk=900).get(2025)
    if test is not None and len(test) >= 30:
        r_s, n_s = panel.pearson(test["rating_shrunk"], test["hedef"])
        r_raw, _ = panel.pearson(test["rating_dk"], test["hedef"])
        lines.append(f"TEST 2025->2026 (n={n_s}): shrunk r={r_s:.4f} | ham r={r_raw:.4f}")
        lines.append(f"(WP0.1 referansi: ham rating 0.469 — o olcum players tablosu panelindeydi)")
        panel.s(f"  k={best_k}; TEST shrunk r={r_s:.4f} vs ham r={r_raw:.4f} (n={n_s})")
    else:
        lines.append("TEST cifti (2025->2026) yetersiz — tam veri sonrasi tekrar kos.")

    az = ps[ps["dk"].between(90, 400) & ps["rating_dk"].notna()].nlargest(5, "rating_dk")
    if len(az):
        lines.append("\nAz-dakikali uclarin bastirilmasi (kabul kaniti):")
        for _, r in az.iterrows():
            lines.append(f"- {r['name']}: dk={int(r['dk'])} ham={r['rating_dk']:.2f} "
                         f"-> shrunk={r['rating_shrunk']:.2f}")

    panel.save_metric("shrunk", ps[["player_id", "season_end", "rating_shrunk"]])
    panel.write_report("shrunk_report.md", "\n".join(lines))
    return {"ok": True, "not": f"k={best_k} | rapor: analytics/output/shrunk_report.md"}
