"""WP0.2 — Sinyal-ağırlıklı kompozit kurtarma denemesi (BLUEPRINT §D/P0).

WP0.1 kanıtladı: düz-ortalama Genel_adj, ham rating'i (Pearson 0.469) geçemiyor.
Ama bazı temalar (İlerletme 0.371, ŞansYaratma 0.259) gerçek sinyal taşıyor.
Soru: rating + bu temaların DOĞRUSAL BİRLEŞİMİ, rating'i tek başına geçebiliyor mu?

TEMPORAL SPLIT (leakage yok):
  ÖĞRENME:  özellikler_2024 -> hedef rating_2025   (katsayılar burada seçilir)
  TEST:     özellikler_2025 -> hedef rating_2026   (katsayılar SABİT, sadece uygulanır)

Kabul: test Pearson >= 0.48 ise SalvageScore doğar (scout_report'a girmeye aday).
< 0.48 ise kompozit tamamen emekli -> WP0.3 (acil dürüstlük yaması) uygulanır.

Kullanım:
    python analytics/salvage_composite.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scouting"))
sys.path.insert(0, str(ROOT))

from composite import THEME_NAMES  # noqa: E402
from trend import season_composites  # noqa: E402

FEATURES = ["rating", "Ilerletme", "SansYaratma"]  # WP0.1 sinyal sıralamasına göre
THRESHOLD = 0.48


def s(t):
    print(str(t).encode("ascii", "replace").decode())


def build_panel() -> pd.DataFrame:
    sc = season_composites(min_minutes=600)
    keep = ["sofascore_id", "yr", "rating"] + [t for t in THEME_NAMES if t in sc.columns]
    sc = sc[keep].copy()

    def piv(col):
        return sc.pivot_table(index="sofascore_id", columns="yr", values=col)

    panel = pd.DataFrame(index=piv("rating").index)
    for col in FEATURES:
        p = piv(col)
        for yr in (2024, 2025, 2026):
            panel[f"{col}_{yr}"] = p.get(yr)
    return panel


def fit_lstsq(X: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Basit OLS (bias dahil). sklearn gerekmez."""
    Xb = np.column_stack([np.ones(len(X)), X])
    coef, *_ = np.linalg.lstsq(Xb, y, rcond=None)
    return coef  # [bias, w1, w2, ...]


def predict(coef: np.ndarray, X: np.ndarray) -> np.ndarray:
    return coef[0] + X @ coef[1:]


def metrics(pred: pd.Series, actual: pd.Series) -> tuple[int, float, float]:
    """pred/actual zaten çağrı noktalarında tutarlı index taşır (ikisi de
    sofascore_id ya da ikisi de düz RangeIndex) — reset_index YAPMA, aksi halde
    pandas concat yanlış hizalar (bkz. bug: test n=2867 yerine n=2 çıkmıştı)."""
    d = pd.concat([pd.Series(pred), pd.Series(actual)], axis=1,
                  keys=["p", "a"]).dropna()
    if len(d) < 30:
        return len(d), np.nan, np.nan
    pear = d["p"].corr(d["a"])
    spear = d["p"].rank().corr(d["a"].rank())
    return len(d), pear, spear


def main() -> None:
    panel = build_panel()

    # --- ÖĞRENME: 2024 -> 2025 ---
    learn_cols_x = [f"{c}_2024" for c in FEATURES]
    learn_col_y = "rating_2025"
    learn = panel.dropna(subset=learn_cols_x + [learn_col_y])
    Xl = learn[learn_cols_x].to_numpy(float)
    yl = learn[learn_col_y].to_numpy(float)
    coef = fit_lstsq(Xl, yl)

    s("=== WP0.2 SALVAGE — Ogrenme (2024 -> 2025), n=%d ===" % len(learn))
    for name, w in zip(FEATURES, coef[1:]):
        s(f"  agirlik {name:14} = {w:+.4f}")
    s(f"  bias = {coef[0]:+.4f}")

    # Öğrenme setinde kendi-uyumu (bilgi amaçlı, kabul kriteri DEĞİL)
    fit_pred = predict(coef, Xl)
    _, p_fit, _ = metrics(pd.Series(fit_pred), pd.Series(yl))
    s(f"  (ogrenme-ici uyum Pearson: {p_fit:.3f} -- bu ASLA kabul kriteri degil)")

    # --- TEST: 2025 -> 2026 (katsayilar SABIT) ---
    test_cols_x = [f"{c}_2025" for c in FEATURES]
    test_col_y = "rating_2026"
    test = panel.dropna(subset=test_cols_x + [test_col_y])
    Xt = test[test_cols_x].to_numpy(float)
    yt = test[test_col_y]
    salvage_pred = pd.Series(predict(coef, Xt), index=test.index)

    n, p_test, sp_test = metrics(salvage_pred, yt)
    _, p_rating, _ = metrics(test["rating_2025"], yt)

    s(f"\n=== TEST (2025 -> 2026, n={n}) -- katsayilar SABIT, leakage yok ===")
    s(f"{'Tahminci':20} {'Pearson':>8} {'Spearman':>9}")
    s(f"{'SalvageScore':20} {p_test:8.3f} {sp_test:9.3f}")
    s(f"{'Ham rating (baseline)':20} {p_rating:8.3f}")

    gecti = p_test >= THRESHOLD
    beat_baseline = p_test > p_rating
    if gecti and beat_baseline:
        verd = f"BASARILI -- SalvageScore esigi (%.2f) gecti VE rating'i de geciyor. scout_report'a aday." % THRESHOLD
    elif beat_baseline:
        verd = f"KISMEN -- rating'i geciyor ama esik ({THRESHOLD}) altinda. Dikkatli kullan / WP0.3'u da uygula."
    else:
        verd = "BASARISIZ -- rating'i gecemiyor. Kompozit tamamen emekli, WP0.3 (acil durustluk yamasi) uygulanmali."

    s(f"\n>>> VERDIKT: {verd}")
    s(f"    (test Pearson: SalvageScore {p_test:.3f} vs ham rating {p_rating:.3f}, esik {THRESHOLD})")

    out = ROOT / "scouting" / "output" / "salvage_composite_report.md"
    lines = [
        "# WP0.2 -- Salvage Composite (sinyal-agirlikli kompozit denemesi)\n",
        f"Ogrenme (2024->2025, n={len(learn)}):",
        "| Ozellik | Agirlik |", "|---|---|",
    ]
    for name, w in zip(FEATURES, coef[1:]):
        lines.append(f"| {name} | {w:+.4f} |")
    lines.append(f"| bias | {coef[0]:+.4f} |")
    lines += [
        f"\nTest (2025->2026, n={n}, katsayilar SABIT):",
        "| Tahminci | Pearson | Spearman |", "|---|---|---|",
        f"| SalvageScore | {p_test:.3f} | {sp_test:.3f} |",
        f"| Ham rating (baseline) | {p_rating:.3f} | - |",
        f"\n**Verdikt:** {verd}",
    ]
    out.write_text("\n".join(lines), encoding="utf-8")
    s(f"\nRapor: {out}")
    s("Sonucu paylas -> BLUEPRINT SH'ye islenecek.")


if __name__ == "__main__":
    main()
