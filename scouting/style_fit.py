"""Fenerbahçe stil-uyum modeli — VERİ ODAKLI (kadro centroid'i).

Fenerbahçe'nin mevcut kadrosunun her mevkideki (spos) ortalama tema profili
(centroid) çıkarılır; aday, KENDİ mevkisindeki Fener centroid'ine kosinüs
benzerliğiyle skorlanır → "Fener'in o mevkideki oyuncularının oynadığı stile ne
kadar benziyor". Bir mevkide Fener oyuncusu yoksa genel Fener centroid'ine düşer.

Alternatif (config'le ideal stil vektörü) mümkün ama varsayılan bu veri-odaklı
yöntemdir — takımın gerçek profilini yansıtır.

Kullanım:
    python scouting/style_fit.py --max-age 23 --max-value 25000000 --top 25
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR, load_players
from composite import THEME_NAMES, add_composites, add_spos


def _vec(row_like) -> np.ndarray:
    return pd.to_numeric(pd.Series({t: row_like[t] for t in THEME_NAMES}),
                         errors="coerce").fillna(50.0).to_numpy(float)


def _cos(a: np.ndarray, b: np.ndarray) -> float:
    na, nb = np.linalg.norm(a), np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(a @ b / (na * nb))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=450)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--max-value", type=float, default=None)
    ap.add_argument("--top", type=int, default=25)
    args = ap.parse_args()

    # Tüm havuz (yaş sınırsız) → percentile tabanı + Fener centroid'i tutarlı
    df = load_players(min_minutes=args.min_minutes)
    df = add_composites(add_spos(df))

    fener = df[df["team_name"].fillna("").str.contains("Fenerbah")]
    if fener.empty:
        print("Fenerbahce oyuncusu bulunamadi (team_name)."); return
    centroids = fener.groupby("spos")[THEME_NAMES].mean()
    overall = fener[THEME_NAMES].mean().to_numpy(float)

    def centroid_for(spos: str) -> np.ndarray:
        if spos in centroids.index:
            v = centroids.loc[spos].to_numpy(float)
            if not np.isnan(v).all():
                return np.nan_to_num(v, nan=50.0)
        return np.nan_to_num(overall, nan=50.0)

    # Adaylar: Fener hariç + filtreler
    cand = df[~df["team_name"].fillna("").str.contains("Fenerbah")].copy()
    cand = cand[cand["age"].notna() & (cand["age"] <= args.max_age)]
    if args.max_value is not None:
        cand = cand[cand["market_value_eur"].isna() | (cand["market_value_eur"] <= args.max_value)]

    scores = []
    for _, r in cand.iterrows():
        scores.append(_cos(_vec(r), centroid_for(r["spos"])) * 100)
    cand["style_fit"] = scores
    ranked = cand.sort_values("style_fit", ascending=False)

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    s(f"=== FENERBAHCE STIL-UYUM — top {args.top} (kadro centroid benzerligi) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        s(f"{i:2d}. %{r.style_fit:.0f} | {r.name} ({int(r.age)}) {r.spos} | "
          f"{r.team_name} [{r.tournament_name}] | rating {r.rating:.2f} | {mv}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "market_value_eur", "style_fit"] + THEME_NAMES
    ranked[out_cols].to_csv(OUTPUT_DIR / "style_fit.csv", index=False, encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / 'style_fit.csv'}")


if __name__ == "__main__":
    main()
