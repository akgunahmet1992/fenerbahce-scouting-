"""Backtest — modelin isabetini sayısal kanıtla (Blueprint Gün 10).

Soru: 2025'te (24/25) bildiğimiz skorlarla, 2026'daki (25/26) gerçeği ne kadar
öngörebiliyorduk? Özellikle Gün 7-8'de eklenen TREND sinyali naif tahminden
daha mı iyi? 3 sezon verisi (2024/2025/2026) tam da bunun için.

Yöntem — karar anı 2025, sonuç 2026:
  Naif      = Genel_adj_2025                    (oyuncu aynı kalır varsayımı)
  Trend'li  = Genel_adj_2025 + eğim(2024→2025)  (bir yıl ileri ekstrapolasyon)
  Potansiyel= potential_2025 (yaş-eğrisi + trend)
  Gerçek    = Genel_adj_2026
Metrik: Pearson/Spearman korelasyon + MAE. Ana test: trend'li, naifi geçiyor mu?
Somut: 2025'te "yükselecek" dediğimiz top-N gerçekten yükseldi mi (isabet %).

Kullanım:
    python scouting/backtest.py
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR
from potential import SHRINK, add_potential
from trend import season_composites

D0, D1 = 2025, 2026  # karar yılı, sonuç yılı


def s(t):
    print(str(t).encode("ascii", "replace").decode())


def build_frame(min_minutes: int) -> pd.DataFrame:
    """Karar(2025)+sonuç(2026) sezonu olan oyuncular; tahminler + gerçek."""
    sc = season_composites(min_minutes)
    g = sc.pivot_table(index="sofascore_id", columns="yr", values="Genel_adj")
    # kimlik (son bilinen) + 2025 yaşı
    ident = sc.sort_values("yr").groupby("sofascore_id").agg(
        name=("name", "last"), spos=("spos", "last"), team=("team_name", "last"))
    age25 = sc[sc["yr"] == D0].set_index("sofascore_id")["season_age"]

    df = pd.DataFrame(index=g.index)
    df["g24"] = g.get(D0 - 1)
    df["g25"] = g.get(D0)
    df["g26"] = g.get(D1)
    df = df.dropna(subset=["g25", "g26"])            # karar + sonuç şart
    df = df.join(ident).join(age25.rename("age25"))

    # 1 yıllık eğim (2024 varsa gerçek, yoksa 0)
    df["egim"] = (df["g25"] - df["g24"]).where(df["g24"].notna(), 0.0)

    # Tahminler
    df["naif"] = df["g25"]
    df["trendli"] = df["g25"] + df["egim"].clip(-8, 12)
    # Mean-reversion: mevki ortalamasına doğru büz (SHRINK)
    pos_mean = df.groupby("spos")["g25"].transform("mean").fillna(df["g25"].mean())
    df["meanrev"] = pos_mean + SHRINK * (df["g25"] - pos_mean)
    # potansiyel_2025: yeni (mean-reversion tabanlı) potential.add_potential
    tmp = pd.DataFrame({"Genel_adj": df["g25"], "age": df["age25"], "spos": df["spos"]})
    df["potansiyel"] = add_potential(tmp)["potential"].to_numpy()

    df["gercek"] = df["g26"]
    df["delta"] = df["g26"] - df["g25"]               # gerçek değişim
    return df.reset_index()


def corr_row(pred: pd.Series, actual: pd.Series) -> tuple[float, float, float]:
    p = pred.corr(actual, method="pearson")
    # Spearman = sıralamaların Pearson'ı (scipy gerekmez)
    sp = pred.rank().corr(actual.rank(), method="pearson")
    mae = (pred - actual).abs().mean()
    return p, sp, mae


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()

    df = build_frame(args.min_minutes)
    if len(df) < 30:
        s(f"Yetersiz ortak-sezon verisi ({len(df)} oyuncu)."); return

    lines = ["# Backtest — Model Isabeti (karar 2025 -> sonuc 2026)\n",
             f"Ortak (2025+2026, >= {args.min_minutes} dk) oyuncu: **{len(df)}**\n",
             "## 1) Tahmin ~ Gercek korelasyonu (yuksek = iyi)\n",
             "| Tahmin | Pearson | Spearman | MAE |",
             "|---|---|---|---|"]
    s(f"=== BACKTEST (karar {D0} -> sonuc {D1}, {len(df)} oyuncu) ===")
    s(f"\n{'Tahmin':12} {'Pearson':>8} {'Spearman':>9} {'MAE':>7}")
    preds = {"Naif (g2025)": "naif", "Trend'li": "trendli",
             "MeanRev": "meanrev", "Potansiyel": "potansiyel"}
    scores = {}
    for label, col in preds.items():
        p, sp, mae = corr_row(df[col], df["gercek"])
        scores[col] = (p, sp, mae)
        s(f"{label:12} {p:8.3f} {sp:9.3f} {mae:7.2f}")
        lines.append(f"| {label} | {p:.3f} | {sp:.3f} | {mae:.2f} |")

    # Ana verdikt: trend'li naifi gecti mi?
    pn, _, mn = scores["naif"]; pt, _, mt = scores["trendli"]
    verd = ("TREND KATKI SAGLIYOR (naiften iyi)" if (pt > pn or mt < mn)
            else "trend naiften belirgin iyi degil")
    s(f"\n>>> VERDIKT: {verd}  (Pearson {pn:.3f}->{pt:.3f}, MAE {mn:.2f}->{mt:.2f})")
    lines += [f"\n**Verdikt:** {verd} — Pearson {pn:.3f}->{pt:.3f}, MAE {mn:.2f}->{mt:.2f}.\n",
              "## 2) 'Yukselecek' isabet testi\n"]

    # Somut: 2025'te en cok yukselecek dedigimiz (egim) top-N gercekten yukseldi mi
    base = (df["delta"] > 0).mean() * 100
    for tag, sub in [("TUM", df), ("U23 (2026'da <=23)", df[df["age25"].notna() & (df["age25"] <= 22)])]:
        if len(sub) < args.top:
            continue
        picks = sub.sort_values("egim", ascending=False).head(args.top)
        hit = (picks["delta"] > 0).mean() * 100
        avg = picks["delta"].mean()
        s(f"\n[{tag}] top-{args.top} yukselen tahmini: isabet %{hit:.0f} "
          f"(taban %{base:.0f}), ort. gercek degisim {avg:+.1f}")
        lines.append(f"- **{tag}**: top-{args.top} yukselen tahmini isabet **%{hit:.0f}** "
                     f"(taban %{base:.0f}), ort. gercek degisim {avg:+.1f} puan.")

    # Ornek: en isabetli yukselen tahminler (U23)
    u = df[df["age25"].notna() & (df["age25"] <= 22)].sort_values("egim", ascending=False).head(12)
    s(f"\n=== 2025'te yukselecek denen genc oyuncular — 2026 gercegi ===")
    lines.append("\n## 3) Ornek: 2025'te yukselecek denen gencler\n")
    lines.append("| Oyuncu | Mevki | 2025 | 2026 | Degisim |")
    lines.append("|---|---|---|---|---|")
    for r in u.itertuples(index=False):
        mark = "OK" if r.delta > 0 else "X"
        s(f"  [{mark}] {r.name} ({r.spos}) | 2025:{r.g25:.0f} -> 2026:{r.g26:.0f} ({r.delta:+.0f})")
        lines.append(f"| {r.name} | {r.spos} | {r.g25:.0f} | {r.g26:.0f} | {r.delta:+.0f} |")

    out = OUTPUT_DIR / "backtest_report.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    s(f"\nRapor: {out}")


if __name__ == "__main__":
    main()
