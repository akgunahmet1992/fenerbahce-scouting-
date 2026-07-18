"""Değer / Moneyball modeli — kompozit kalite ÷ piyasa değeri.

Genel kompozit skoru (0-100) yüksek ama piyasa değeri düşük oyuncular =
"değerinin altında" (undervalued). Verimlilik mevki içinde yüzdeliğe çevrilir,
böylece pozisyonlar adil kıyaslanır. Piyasa değeri NULL olan sıralamaya girmez.

Kullanım:
    python scouting/value_model.py --max-age 23 --max-value 25000000 --top 25
"""
from __future__ import annotations

import argparse

import pandas as pd

from common import OUTPUT_DIR, load_players, pct
from composite import add_composites, add_spos


def add_value_score(df: pd.DataFrame, buffer_m: float = 8.0) -> pd.DataFrame:
    """value_eff = Genel_adj**2 / (değer[M€] + tampon); mevki-içi 0-100 = value_score.

    - **Kalite-ağırlıklı:** kaliteyi KARELEYEREK saf ucuzluğun baskınlığı kırılır —
      düşük-kaliteli 0.5M'lik oyuncu artık otomatik zirveye çıkmaz; kaliteli-biraz
      pahalı onu geçer. (buffer 8M: çok ucuz oyuncular arası fiyat farkı yumuşar.)
    - Piyasa değeri: Transfermarkt (tm_market_value_eur) varsa onu, yoksa Sofascore.
    - Taban skor lig-düzeltilmiş `Genel_adj` (yoksa Genel).
    - Sözleşme fırsatı: bitişe ≤12 ay kalana ×1.15 + SozlesmeFirsati bayrağı.
    """
    # Piyasa değeri coalesce (TM öncelikli)
    mv = pd.to_numeric(df["market_value_eur"], errors="coerce")
    if "tm_market_value_eur" in df.columns:
        tm = pd.to_numeric(df["tm_market_value_eur"], errors="coerce")
        mv = tm.where(tm.notna(), mv)
    df["mv_best_eur"] = mv
    mv_m = mv / 1e6

    # Sözleşme bitişine kalan ay (TM)
    if "tm_contract_expiry" in df.columns:
        exp = pd.to_datetime(df["tm_contract_expiry"], errors="coerce")
        df["sozlesme_ay"] = (exp - pd.Timestamp.today().normalize()).dt.days / 30.44
    else:
        df["sozlesme_ay"] = pd.NA
    firsat = df["sozlesme_ay"].notna() & (df["sozlesme_ay"] <= 12)
    df["SozlesmeFirsati"] = firsat

    # Taban: DOĞRULANMIŞ eksen BGP_pct (v1.5; Genel_adj emekli — WP0.1/0.2).
    if "BGP_pct" not in df.columns:
        from common import add_bgp  # noqa: PLC0415 - döngüsel importu önle
        df = add_bgp(df)
    base = pd.to_numeric(df["BGP_pct"], errors="coerce")
    eff = (base ** 2) / (mv_m + buffer_m)   # kalite-ağırlıklı (kare) — ucuzluk baskınlığı kırılır
    eff = eff * firsat.map({True: 1.15, False: 1.0})
    df["value_eff"] = eff
    df.loc[mv_m.isna(), "value_eff"] = pd.NA
    df["value_score"] = df.groupby("spos")["value_eff"].transform(pct)
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--max-value", type=float, default=None)
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument("--exclude-fener", action="store_true")
    args = ap.parse_args()

    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    df = add_composites(add_spos(df))
    if args.max_value is not None:
        df = df[df["market_value_eur"].isna() | (df["market_value_eur"] <= args.max_value)]
    if args.exclude_fener:
        df = df[~df["team_name"].fillna("").str.contains("Fenerbah")]
    df = add_value_score(df)
    ranked = df[df["value_score"].notna()].sort_values("value_score", ascending=False)

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    s(f"=== DEGER / MONEYBALL — top {args.top} (BGP-tabanli kalite / deger; v1.5) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mv = f"{r.mv_best_eur/1e6:.1f}M" if pd.notna(r.mv_best_eur) else "?"
        firsat = " *SOZLESME<1yil" if getattr(r, "SozlesmeFirsati", False) else ""
        s(f"{i:2d}. {r.value_score:.0f} | {r.name} ({int(r.age)}) {r.spos} | "
          f"{r.team_name} [{r.tournament_name}] | Kalite {r.BGP_pct:.0f} (BGP {r.BGP:.2f}) | "
          f"{mv}{firsat}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "BGP", "BGP_pct", "mv_best_eur", "sozlesme_ay",
                "SozlesmeFirsati", "value_eff", "value_score"]
    ranked[[c for c in out_cols if c in ranked.columns]].to_csv(
        OUTPUT_DIR / "value_model.csv", index=False, encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / 'value_model.csv'}")


if __name__ == "__main__":
    main()
