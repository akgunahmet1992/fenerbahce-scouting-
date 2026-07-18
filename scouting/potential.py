"""Potansiyel / yaş-projeksiyon modeli — genç oyuncu tavanı tahmini.

DİKKAT (proxy): Sofascore'da FM'deki gibi "potansiyel yetenek (PA)" YOK. Burada
tavan, YAŞ EĞRİSİ + mevcut performansla tahmin edilir: zirve ~26 yaş kabul
edilir; zirveye uzak + bugün zaten iyi olan oyuncu daha yüksek tavan alır.
Bu bir kestirim, kesin değil — raporlarda böyle belirtilir.

potential = min(100, Genel + yıl_zirveye * kazanç * yetenek_ağırlığı)
  yetenek_ağırlığı = 0.4 + 0.6*(Genel/100)  → bugün iyi olan daha çok büyür.

Kullanım:
    python scouting/potential.py --max-age 21 --top 25
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR, load_players
from composite import add_composites, add_spos

PEAK_AGE = 26
GAIN_PER_YEAR = 2.0   # yıl başına ham puan kazancı (yetenekle ölçeklenir)
# Backtest bulgusu (Gün 10): tek-yıllık trendi ileri taşımak tahmini BOZUYOR
# (ortalamaya dönüş). Doğru yaklaşım: mevcut skoru mevki ortalamasına doğru büz.
SHRINK = 0.65         # 1-yıllık kalıcılık (naif Pearson ~0.65); aşırı skorlar geriler


def add_potential(df: pd.DataFrame) -> pd.DataFrame:
    """Mean-reversion tabanlı potansiyel (Backtest Gün 10 ile kalibre edildi).

    1) MEAN-REVERSION: mevcut lig-düzeltilmiş skor, mevki ortalamasına doğru
       büzülür (regressed = ort + SHRINK*(skor-ort)). Aşırı yüksek skorlar kısmen
       şanstır → geriler; aşırı düşük → kalkar. Bu, "gelecek sezon" için naif
       skordan daha kalibre bir 'gerçek seviye' tahminidir.
    2) YAŞ EĞRİSİ: genç oyuncuya makul bir gelişim payı eklenir (zirve ~26).
    Trend ekstrapolasyonu SKORA KATILMAZ — backtest zarar verdiğini kanıtladı;
    trend yalnızca scout_report'ta açıklayıcı kolon olarak kalır.
    """
    # Taban: DOĞRULANMIŞ eksen BGP_pct (v1.5; Genel_adj emekli — WP0.1/0.2).
    if "BGP_pct" not in df.columns:
        from common import add_bgp  # noqa: PLC0415
        df = add_bgp(df)
    cur = pd.to_numeric(df["BGP_pct"], errors="coerce")
    df["_cur"] = cur
    if "spos" in df.columns:
        pos_mean = df.groupby("spos")["_cur"].transform("mean")
    else:
        pos_mean = pd.Series(cur.mean(), index=df.index)
    pos_mean = pos_mean.fillna(cur.mean())
    regressed = pos_mean + SHRINK * (cur - pos_mean)   # ortalamaya dönüş

    years = (PEAK_AGE - df["age"]).clip(lower=0, upper=8)
    talent_w = 0.4 + 0.6 * (regressed / 100)
    age_uplift = years * GAIN_PER_YEAR * talent_w

    df["potential"] = np.clip(regressed + age_uplift, 0, 100)
    df["ceiling_gain"] = df["potential"] - cur
    df["high_ceiling"] = (df["age"] <= 21) & (cur >= 55) & (df["potential"] >= 70)
    df.drop(columns=["_cur"], inplace=True)
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=21)
    ap.add_argument("--max-value", type=float, default=None)
    ap.add_argument("--top", type=int, default=25)
    args = ap.parse_args()

    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    df = add_composites(add_spos(df))
    if args.max_value is not None:
        df = df[df["market_value_eur"].isna() | (df["market_value_eur"] <= args.max_value)]
    df = add_potential(df)
    ranked = df[df["potential"].notna()].sort_values("potential", ascending=False)

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    s(f"=== POTANSIYEL / YAS-PROJEKSIYON — top {args.top} (proxy, PA degil) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        star = " *TAVAN" if r.high_ceiling else ""
        s(f"{i:2d}. {r.potential:.0f} (bugun {r.BGP_pct:.0f}, +{r.ceiling_gain:.0f}) | "
          f"{r.name} ({int(r.age)}) {r.spos} | {r.team_name} | {mv}{star}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "BGP", "BGP_pct", "potential", "ceiling_gain", "high_ceiling",
                "market_value_eur"]
    ranked[out_cols].to_csv(OUTPUT_DIR / "potential.csv", index=False, encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / 'potential.csv'}")
    s("Not: Tavan tahmini yas egrisi + mevcut performans proxy'sidir, kesin degildir.")


if __name__ == "__main__":
    main()
