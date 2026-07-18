"""U23 deger-verimliligi modeli + wonderkid listesi.

base_quality = mevki ici rating pct (.60) + per-90 hucum katkisi (xG+xA+gol+asist) pct (.40).
age_bonus = 1 + (23-yas)*0.06 ile genclik odullenir; skor market_value mevki-ici pct'ine
bolunerek ucuz+genc+iyi oyuncular one cikarilir. Wonderkid: yas<=20, dk>=900, rating pct>=80.
"""

import pandas as pd

# --- legacy/ klasorunden calisabilmek icin path ayari (otomatik eklendi) ---
import sys as _s
from pathlib import Path as _P
_s.path.insert(0, str(_P(__file__).resolve().parent.parent))         # scouting/
_s.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))  # proje koku
# --------------------------------------------------------------------------
from common import load_players, pct, per90, OUTPUT_DIR


def safe_print(text):
    """Windows cp1254 konsolu icin guvenli yazdirma."""
    print(str(text).encode("ascii", "replace").decode())


def main():
    df = load_players(min_minutes=450, max_age=23)

    # --- Per-90 hucum katkisi karisimi ---
    contrib_cols = ["expected_goals", "expected_assists", "goals", "assists"]
    contrib = pd.Series(0.0, index=df.index)
    for col in contrib_cols:
        contrib = contrib + per90(df, col).fillna(0)
    df["contrib90"] = contrib

    # --- Mevki ici yuzdelikler ---
    df["rating_pct"] = df.groupby("position")["rating"].transform(pct)
    df["contrib_pct"] = df.groupby("position")["contrib90"].transform(pct)

    # --- 2) Temel kalite ---
    df["base_quality"] = df["rating_pct"] * 0.60 + df["contrib_pct"] * 0.40

    # --- 3) Genclik carpani ---
    df["age_bonus"] = 1 + (23 - df["age"]) * 0.06

    # --- 4) Deger skoru (market_value NULL ise siralamaya girmez) ---
    has_mv = df["market_value_eur"].notna()
    df["mv_pct"] = pd.NA
    df.loc[has_mv, "mv_pct"] = (
        df.loc[has_mv].groupby("position")["market_value_eur"].transform(pct)
    )
    df["mv_pct"] = pd.to_numeric(df["mv_pct"], errors="coerce")
    df["value_score"] = df["base_quality"] * df["age_bonus"] / (df["mv_pct"] + 25)

    # --- 5) Wonderkid bayragi (U23 havuzu icindeki mevki-ici pct'e gore) ---
    df["wonderkid"] = (
        (df["age"] <= 20)
        & (df["minutes_played"] >= 900)
        & (df["rating_pct"] >= 80)
    )

    # --- 6) CSV cikisi ---
    out_cols = [
        "name", "age", "position", "team_name", "tournament_name",
        "rating", "minutes_played", "goals", "assists",
        "expected_goals", "expected_assists", "contrib90",
        "market_value_eur", "base_quality", "age_bonus",
        "mv_pct", "value_score", "wonderkid", "profile_url",
    ]
    out_cols = [c for c in out_cols if c in df.columns]
    out = df.sort_values("value_score", ascending=False, na_position="last")[out_cols]
    out_path = OUTPUT_DIR / "model_value_u23.csv"
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    safe_print(f"CSV yazildi: {out_path} ({len(out)} satir)")

    # --- Konsol: deger-verimliligi ilk 15 ---
    safe_print("\n=== DEGER-VERIMLILIGI ILK 15 (U23) ===")
    top15 = out[out["value_score"].notna()].head(15)
    for i, r in enumerate(top15.itertuples(index=False), 1):
        safe_print(
            f"{i:2d}. {r.name} | {int(r.age)} | {r.position} | {r.team_name} | "
            f"{r.tournament_name} | rating {r.rating:.2f} | "
            f"MV {r.market_value_eur:,.0f} EUR | skor {r.value_score:.3f}"
        )

    # --- Konsol: wonderkid listesi tamami ---
    wk = df[df["wonderkid"]].sort_values("rating_pct", ascending=False)
    safe_print(f"\n=== WONDERKID LISTESI ({len(wk)} oyuncu) ===")
    for i, r in enumerate(wk.itertuples(index=False), 1):
        mv = f"{r.market_value_eur:,.0f} EUR" if pd.notna(r.market_value_eur) else "MV yok"
        safe_print(
            f"{i:2d}. {r.name} | {int(r.age)} | {r.position} | {r.team_name} | "
            f"{r.tournament_name} | rating {r.rating:.2f} | {mv}"
        )


if __name__ == "__main__":
    main()
