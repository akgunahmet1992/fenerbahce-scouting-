"""Benzer oyuncu / alternatif bulucu — tema profili kosinüs benzerliği.

Her oyuncu 7 kompozit tema (0-100) ile bir vektör olur. Bir hedef oyuncuya AYNI
mevkideki en benzer profilleri kosinüs benzerliğiyle bulur. `--cheaper` ile
hedeften daha ucuz benzerleri süzerek pahalı bir transfer hedefine ulaşılabilir
alternatif üretir.

Kullanım:
    python scouting/similarity.py --like "Arda Guler"
    python scouting/similarity.py --like "Kenan Yildiz" --cheaper --max-value 25000000
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR, load_players
from composite import THEME_NAMES, add_composites, add_spos


def _feature_matrix(df: pd.DataFrame) -> np.ndarray:
    # Eksik tema = 50 (nötr) → benzerliği bozmaz
    return df[THEME_NAMES].apply(pd.to_numeric, errors="coerce").fillna(50.0).to_numpy(float)


def find_target(df: pd.DataFrame, like: str) -> pd.Series | None:
    m = df["name"].fillna("").str.contains(like, case=False, regex=False)
    hits = df[m]
    if hits.empty:
        return None
    return hits.sort_values("minutes_played", ascending=False).iloc[0]


def most_similar(df: pd.DataFrame, target: pd.Series, top: int,
                 cheaper: bool) -> pd.DataFrame:
    pool = df[(df["spos"] == target["spos"]) & (df["sofascore_id"] != target["sofascore_id"])].copy()
    if cheaper and pd.notna(target["market_value_eur"]):
        pool = pool[pool["market_value_eur"].notna()
                    & (pool["market_value_eur"] < target["market_value_eur"])]
    if pool.empty:
        return pool
    tvec = df.loc[[target.name], THEME_NAMES].apply(pd.to_numeric, errors="coerce").fillna(50.0).to_numpy(float)[0]
    mat = _feature_matrix(pool)
    tnorm = np.linalg.norm(tvec) or 1.0
    mnorm = np.linalg.norm(mat, axis=1)
    mnorm[mnorm == 0] = 1.0
    pool["similarity"] = (mat @ tvec) / (mnorm * tnorm) * 100
    return pool.sort_values("similarity", ascending=False).head(top)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--like", required=True, help="Hedef oyuncu adı (kısmi eşleşir)")
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--max-value", type=float, default=None, help="Aday değeri tavanı")
    ap.add_argument("--cheaper", action="store_true", help="Sadece hedeften ucuz adaylar")
    ap.add_argument("--top", type=int, default=15)
    args = ap.parse_args()

    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    df = add_composites(add_spos(df))

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    target = find_target(df, args.like)
    if target is None:
        s(f"'{args.like}' bulunamadi (min dakika/yas filtresine takilmis olabilir)."); return
    tmv = f"{target['market_value_eur']/1e6:.1f}M" if pd.notna(target["market_value_eur"]) else "?"
    s(f"HEDEF: {target['name']} ({int(target['age'])}) {target['spos']} | "
      f"{target['team_name']} | rating {target['rating']:.2f} | {tmv}")
    s("  tema profili: " + ", ".join(
        f"{t} {target[t]:.0f}" for t in THEME_NAMES if pd.notna(target[t])))

    if args.max_value is not None:
        df = df[df["market_value_eur"].isna() | (df["market_value_eur"] <= args.max_value)]
    sim = most_similar(df, target, args.top, args.cheaper)
    if sim.empty:
        s("Uygun benzer oyuncu bulunamadi."); return

    tag = " (daha ucuz)" if args.cheaper else ""
    s(f"\n=== EN BENZER {len(sim)} OYUNCU{tag} ===")
    for i, r in enumerate(sim.itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        s(f"{i:2d}. %{r.similarity:.0f} | {r.name} ({int(r.age)}) | "
          f"{r.team_name} [{r.tournament_name}] | rating {r.rating:.2f} | {mv}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "market_value_eur", "similarity"] + THEME_NAMES
    sim[out_cols].to_csv(OUTPUT_DIR / "similarity.csv", index=False, encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / 'similarity.csv'}")


if __name__ == "__main__":
    main()
