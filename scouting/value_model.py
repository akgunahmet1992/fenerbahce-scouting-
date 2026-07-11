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


def add_value_score(df: pd.DataFrame, buffer_m: float = 3.0) -> pd.DataFrame:
    """value_eff = Genel / (değer[M€] + tampon); mevki-içi 0-100 = value_score."""
    mv_m = pd.to_numeric(df["market_value_eur"], errors="coerce") / 1e6
    df["value_eff"] = df["Genel"] / (mv_m + buffer_m)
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

    s(f"=== DEGER / MONEYBALL — top {args.top} (Genel kalite / piyasa degeri) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        s(f"{i:2d}. {r.value_score:.0f} | {r.name} ({int(r.age)}) {r.spos} | "
          f"{r.team_name} [{r.tournament_name}] | Genel {r.Genel:.0f} | rating "
          f"{r.rating:.2f} | {mv}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "Genel", "market_value_eur", "value_eff", "value_score"]
    ranked[out_cols].to_csv(OUTPUT_DIR / "value_model.csv", index=False,
                            encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / 'value_model.csv'}")


if __name__ == "__main__":
    main()
