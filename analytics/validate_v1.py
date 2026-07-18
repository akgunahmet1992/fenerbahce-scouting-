"""WP0.1 — DOĞRULAMA KAPISI: v1 kompoziti ham rating'i geçiyor mu? (BLUEPRINT P0)

Soru: 2025 sezonu verisiyle 2026 sezonu performansını EN İYİ ne öngörüyor?
  - Genel_adj_2025 (bizim lig-düzeltilmiş kompozitimiz)
  - rating_2025      (ham Sofascore rating — BASELINE)
  - market_value     (piyasanın değerlendirmesi — güçlü baseline)
  - her tema_2025    (hangi temalar gerçek sinyal taşıyor?)

Gerçek/dış çıktı = rating_2026 (Sofascore'un kendi kalite ölçümü) VE Genel_adj_2026.

ALTIN KURAL: Genel_adj, ham rating'i GEÇEMİYORSA kompozit sahtedir → P2'de
sadeleştir/at. Sonuç BLUEPRINT §H'ye işlenir.

Kullanım:
    python analytics/validate_v1.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scouting"))   # common, trend, composite (bare import'lar)
sys.path.insert(0, str(ROOT))                 # db

from common import OUTPUT_DIR                  # noqa: E402
from composite import THEME_NAMES             # noqa: E402
from trend import season_composites           # noqa: E402

D0, D1 = 2025, 2026   # karar yılı, sonuç yılı


def s(t):
    print(str(t).encode("ascii", "replace").decode())


def metrics(pred: pd.Series, actual: pd.Series) -> tuple[int, float, float]:
    """(n, Pearson, Spearman) — ikisi de ortak non-null üzerinden."""
    d = pd.concat([pred, actual], axis=1, keys=["p", "a"]).dropna()
    if len(d) < 30:
        return len(d), np.nan, np.nan
    pear = d["p"].corr(d["a"])
    spear = d["p"].rank().corr(d["a"].rank())   # Spearman (scipy yok)
    return len(d), pear, spear


def main() -> None:
    sc = season_composites(min_minutes=600)
    # oyuncu-sezon: Genel_adj, rating, tema'lar, MV, isim
    keep = ["sofascore_id", "yr", "name", "spos", "rating", "Genel_adj",
            "market_value_eur"] + [t for t in THEME_NAMES if t in sc.columns]
    sc = sc[keep].copy()

    # yıl bazında pivotla (sofascore_id x yr)
    def piv(col):
        return sc.pivot_table(index="sofascore_id", columns="yr", values=col)

    gadj = piv("Genel_adj"); rat = piv("rating")
    # MV oyuncu-seviyesi (sezona göre değişmez) → oyuncu başına ilk dolu değer
    mv = sc.dropna(subset=["market_value_eur"]).groupby("sofascore_id")["market_value_eur"].first()

    base = pd.DataFrame(index=gadj.index)
    base["gadj25"] = gadj.get(D0); base["gadj26"] = gadj.get(D1)
    base["rat25"] = rat.get(D0);   base["rat26"] = rat.get(D1)
    base["mv"] = mv
    for t in THEME_NAMES:
        if t in sc.columns:
            base[f"th_{t}"] = piv(t).get(D0)
    base = base.dropna(subset=["rat25", "rat26", "gadj25", "gadj26"])

    n = len(base)
    s(f"=== WP0.1 DOGRULAMA KAPISI (karar {D0} -> sonuc {D1}, {n} oyuncu) ===\n")

    lines = [f"# WP0.1 — Dogrulama Kapisi (v1 kompoziti vs ham rating)\n",
             f"Ortak {D0}+{D1} (>=600 dk) oyuncu: **{n}**\n"]

    # --- Sinav 1: rating_2026'yi (dis kalite olcumu) ne ongoruyor? ---
    s("--- SINAV 1: gelecek RATING'i (rating_2026) tahmin ---")
    s(f"{'Tahminci (2025)':22} {'n':>5} {'Pearson':>8} {'Spearman':>9}")
    lines += ["## Sinav 1: rating_2026 tahmini (yuksek = iyi)\n",
              "| Tahminci (2025) | n | Pearson | Spearman |", "|---|---|---|---|"]
    exam1 = {"Genel_adj (bizim)": "gadj25", "Ham rating (BASELINE)": "rat25",
             "Piyasa degeri": "mv"}
    res1 = {}
    for label, col in exam1.items():
        nn, p, sp = metrics(base[col], base["rat26"])
        res1[col] = p
        s(f"{label:22} {nn:5d} {p:8.3f} {sp:9.3f}")
        lines.append(f"| {label} | {nn} | {p:.3f} | {sp:.3f} |")

    # --- Sinav 2: Genel_adj_2026'yi ne ongoruyor? (kendi metrigimizin gelecegi) ---
    s("\n--- SINAV 2: gelecek Genel_adj (Genel_adj_2026) tahmin ---")
    lines += ["\n## Sinav 2: Genel_adj_2026 tahmini\n",
              "| Tahminci (2025) | n | Pearson | Spearman |", "|---|---|---|---|"]
    for label, col in exam1.items():
        nn, p, sp = metrics(base[col], base["gadj26"])
        s(f"{label:22} {nn:5d} {p:8.3f} {sp:9.3f}")
        lines.append(f"| {label} | {nn} | {p:.3f} | {sp:.3f} |")

    # --- Sinav 3: tema-tema sinyal (rating_2026 ile korelasyon) ---
    s("\n--- SINAV 3: hangi TEMALAR sinyal tasiyor (tema_2025 ~ rating_2026) ---")
    lines += ["\n## Sinav 3: Tema sinyali (tema_2025 ~ rating_2026)\n",
              "| Tema | Pearson |", "|---|---|"]
    theme_corr = []
    for t in THEME_NAMES:
        c = f"th_{t}"
        if c in base.columns:
            _, p, _ = metrics(base[c], base["rat26"])
            theme_corr.append((t, p))
    for t, p in sorted(theme_corr, key=lambda x: -(x[1] if pd.notna(x[1]) else -9)):
        s(f"  {t:14} {p:6.3f}")
        lines.append(f"| {t} | {p:.3f} |")

    # --- VERDIKT ---
    g = res1.get("gadj25", np.nan); r = res1.get("rat25", np.nan)
    if pd.notna(g) and pd.notna(r):
        if g > r + 0.02:
            verd = "KOMPOZIT DEGER KATIYOR — Genel_adj ham rating'i gecti."
        elif g < r - 0.02:
            verd = "KOMPOZIT SAHTE — ham rating daha iyi. P2'de sadelestir/at, rating'i taban al."
        else:
            verd = "BERABERE — kompozit ham rating'e ek deger katmiyor; sadelestirmeyi dusun."
        s(f"\n>>> VERDIKT: {verd}")
        s(f"    (rating_2026 tahmini: Genel_adj {g:.3f} vs ham rating {r:.3f})")
        lines += [f"\n## VERDIKT\n**{verd}**",
                  f"\n(rating_2026 tahmini Pearson: Genel_adj {g:.3f} vs ham rating {r:.3f}.)"]

    out = OUTPUT_DIR / "validate_v1_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    s(f"\nRapor: {out}")
    s("Sonucu paylas -> BLUEPRINT SH'ye islenecek + P2 tasarimi buna gore.")


if __name__ == "__main__":
    main()
