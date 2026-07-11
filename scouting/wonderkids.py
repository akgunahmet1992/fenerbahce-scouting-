"""Wonderkid tarayıcı — LİG BAĞIMSIZ. `players` tablosundaki TÜM oyuncuları
tarar (13 lig + sonradan --leagues ile eklenen herhangi bir lig otomatik dahil).
3 model CSV'sine bağlı DEĞİL → kendi skorunu ham stat + rating'ten üretir.

Wonderkid = çok genç (age ≤ --max-age) + yaşına göre olağanüstü performans.
Sofascore'da FM-potansiyeli yok; proxy: genç yaşta yüksek dakika + yüksek
rating + iyi per90 katkı.

Skor (mevki içinde 0-100 yüzdelik):
  rating_pct (0.45) + per90_pct (0.30) + genç_yaş_bonusu (0.25)
per90 katkı = (gol + asist + xG + xA) / dakika * 90  (savunmacı/kaleci için
düşük olması normal — o yüzden mevki İÇİNDE yüzdelik alınır).

Kullanım:
    python scouting/wonderkids.py                     # age≤19, min≥600
    python scouting/wonderkids.py --max-age 20 --min-minutes 900
    python scouting/wonderkids.py --max-value 20000000    # ≤20M bütçe
    python scouting/wonderkids.py --exclude-leagues "Premier League,LaLiga"  # bu ligleri hariç tut
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"

# detailed_positions ilk kodu -> spesifik mevki (mevki içi yüzdelik için)
POS_MAP = {"GK":"GK","G":"GK","DL":"LB","DR":"RB","DC":"CB","DM":"DM","MC":"CM",
          "ML":"LM","MR":"RM","AML":"LW","LW":"LW","AMR":"RW","RW":"RW","AMC":"AM",
          "ST":"ST","F":"ST"}


def spos(detailed, coarse):
    if isinstance(detailed, str) and detailed.strip():
        first = detailed.split(",")[0].strip().upper()
        if first in POS_MAP:
            return POS_MAP[first]
    return {"G":"GK","D":"CB","M":"CM","F":"ST"}.get(coarse, "CM")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=19)
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-value", type=float, default=None, help="EUR piyasa değeri tavanı")
    ap.add_argument("--top", type=int, default=40)
    ap.add_argument("--exclude-leagues", default="", help="Virgüllü lig adları (hariç tut)")
    args = ap.parse_args()

    eng = get_engine()
    df = pd.read_sql(
        "SELECT name, age, position, detailed_positions, team_name, tournament_name, "
        "market_value_eur, rating, minutes_played, goals, assists, expected_goals, "
        "expected_assists FROM players WHERE age <= %(a)s AND minutes_played >= %(m)s "
        "AND rating IS NOT NULL",
        eng, params={"a": args.max_age, "m": args.min_minutes})
    if df.empty:
        print("Kriterlere uyan oyuncu yok."); return

    excl = [s.strip() for s in args.exclude_leagues.split(",") if s.strip()]
    if excl:
        df = df[~df["tournament_name"].isin(excl)]

    df = df.drop_duplicates(subset=["name", "age"]).copy()
    df["spos"] = [spos(d, c) for d, c in zip(df["detailed_positions"], df["position"])]
    # per90 hücum katkısı
    contrib = (df["goals"].fillna(0) + df["assists"].fillna(0)
               + df["expected_goals"].fillna(0) + df["expected_assists"].fillna(0))
    df["per90"] = contrib / df["minutes_played"] * 90
    # mevki içinde yüzdelik
    df["rating_pct"] = df.groupby("spos")["rating"].rank(pct=True) * 100
    df["per90_pct"] = df.groupby("spos")["per90"].rank(pct=True) * 100
    # genç yaş bonusu: 16 yaş=100, max_age=0 (doğrusal)
    span = max(args.max_age - 15, 1)
    df["youth_bonus"] = ((args.max_age - df["age"]) / span * 100).clip(0, 100)
    df["wk_score"] = df["rating_pct"]*0.45 + df["per90_pct"]*0.30 + df["youth_bonus"]*0.25

    if args.max_value is not None:
        df = df[(df["market_value_eur"].isna()) | (df["market_value_eur"] <= args.max_value)]

    df = df.sort_values("wk_score", ascending=False)
    top = df.head(args.top)
    print(f"=== WONDERKID (age≤{args.max_age}, min≥{args.min_minutes} dk) — {len(df)} aday, top {len(top)} ===")
    for _, x in top.iterrows():
        mv = f"{x['market_value_eur']/1e6:.0f}M" if pd.notna(x['market_value_eur']) else "?"
        line = (f"  {x['wk_score']:.0f} | {x['name']} ({int(x['age'])}) {x['spos']:3} | "
                f"{x['team_name']} [{x['tournament_name']}] | rating {x['rating']:.2f} | "
                f"per90 {x['per90']:.2f} | {mv}")
        print(line.encode('ascii', 'replace').decode('ascii'))

    cols = ["name","age","spos","team_name","tournament_name","rating","per90",
            "minutes_played","market_value_eur","wk_score"]
    df[cols].to_csv(OUT/"wonderkids.csv", index=False, encoding="utf-8-sig")
    print(f"\nCSV: {OUT/'wonderkids.csv'}  (tüm {len(df)} aday)")


if __name__ == "__main__":
    main()
