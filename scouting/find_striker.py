"""Fenerbahçe için santrafor (ST) tarayıcı — TÜM ligler, ≤ yaş, ≤ bütçe.

Santrafor-özel skor (mevki içinde 0-100 yüzdelik):
  rating_pct*0.35 + gol_p90_pct*0.35 + xG_p90_pct*0.30
Ek gösterim: gol, asist, xG, şut isabeti, büyük şans kaçırma, hava topu.

Kullanım:
    python scouting/find_striker.py                       # ≤25 yaş, ≤20M€
    python scouting/find_striker.py --max-age 23 --max-value 15000000
    python scouting/find_striker.py --top 30
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"
ST_CODES = {"ST", "F"}  # detailed_positions ilk kodu santrafor mu


def is_striker(detailed, coarse):
    if isinstance(detailed, str) and detailed.strip():
        return detailed.split(",")[0].strip().upper() in ST_CODES
    return coarse == "F"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=25)
    ap.add_argument("--max-value", type=float, default=20_000_000)
    ap.add_argument("--min-minutes", type=int, default=900)
    ap.add_argument("--top", type=int, default=25)
    args = ap.parse_args()

    eng = get_engine()
    df = pd.read_sql(
        "SELECT name, age, position, detailed_positions, team_name, tournament_name, "
        "market_value_eur, rating, minutes_played, goals, assists, expected_goals, "
        "expected_assists, shots_on_target, big_chances_missed, aerial_duels_won, "
        "attr_attacking FROM players "
        "WHERE age <= %(a)s AND minutes_played >= %(m)s AND rating IS NOT NULL "
        "AND market_value_eur IS NOT NULL AND market_value_eur <= %(v)s",
        eng, params={"a": args.max_age, "m": args.min_minutes, "v": args.max_value})

    df = df[~df["team_name"].fillna("").str.contains("Fenerbah")]
    df = df[[is_striker(d, c) for d, c in zip(df["detailed_positions"], df["position"])]]
    df = df.drop_duplicates(subset=["name", "age"]).copy()
    if df.empty:
        print("Kritere uyan santrafor bulunamadı."); return

    df["goals_p90"] = df["goals"].fillna(0) / df["minutes_played"] * 90
    df["xg_p90"] = df["expected_goals"].fillna(0) / df["minutes_played"] * 90
    df["rating_pct"] = df["rating"].rank(pct=True) * 100
    df["goals_pct"] = df["goals_p90"].rank(pct=True) * 100
    df["xg_pct"] = df["xg_p90"].rank(pct=True) * 100
    df["score"] = df["rating_pct"]*0.35 + df["goals_pct"]*0.35 + df["xg_pct"]*0.30

    df = df.sort_values("score", ascending=False)
    top = df.head(args.top)
    print(f"=== SANTRAFOR (≤{args.max_age} yaş, ≤{args.max_value/1e6:.0f}M€, "
          f"min≥{args.min_minutes}dk) — {len(df)} aday, top {len(top)} ===\n")
    for _, x in top.iterrows():
        print(f"  {x['score']:.0f} | {x['name']} ({int(x['age'])}) {x['team_name']} "
              f"[{x['tournament_name']}] | rating {x['rating']:.2f} | "
              f"{int(x['goals'] or 0)}G {int(x['assists'] or 0)}A | "
              f"xG {x['expected_goals'] or 0:.1f} | gol/90 {x['goals_p90']:.2f} | "
              f"{x['market_value_eur']/1e6:.0f}M€".encode('ascii', 'replace').decode('ascii'))

    cols = ["name","age","team_name","tournament_name","rating","goals","assists",
            "expected_goals","goals_p90","minutes_played","market_value_eur","score"]
    df[cols].to_csv(OUT/"strikers.csv", index=False, encoding="utf-8-sig")
    print(f"\nCSV: {OUT/'strikers.csv'}  (tüm {len(df)} aday)")


if __name__ == "__main__":
    main()
