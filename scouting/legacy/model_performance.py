"""Mevki-ozel U23 performans modeli.

Ham sezon istatistikleri + Sofascore rating ile mevki grubu icinde
yuzdelik (0-100) bazli agirlikli performans skoru uretir.
Cikti: scouting/output/model_performance_u23.csv
"""

import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# --- legacy/ klasorunden calisabilmek icin path ayari (otomatik eklendi) ---
import sys as _s
from pathlib import Path as _P
_s.path.insert(0, str(_P(__file__).resolve().parent.parent))         # scouting/
_s.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))  # proje koku
# --------------------------------------------------------------------------
from common import load_players, pct, OUTPUT_DIR


def p90(df, col):
    """90 dakika basina deger."""
    return df[col].fillna(0) / df["minutes_played"] * 90


def safe_print(text):
    """Windows cp1254 konsol hatalarina karsi guvenli yazdirma."""
    print(str(text).encode("ascii", "replace").decode())


def main():
    df = load_players(min_minutes=450, max_age=23)

    # Per-90 metrikler
    df["ga_p90"] = p90(df, "goals") + p90(df, "assists")
    df["xgxa_p90"] = p90(df, "expected_goals") + p90(df, "expected_assists")
    df["bcc_p90"] = p90(df, "big_chances_created")
    df["dribbles_p90"] = p90(df, "successful_dribbles")
    df["kp_p90"] = p90(df, "key_passes")
    df["ti_p90"] = p90(df, "tackles") + p90(df, "interceptions")
    df["tic_p90"] = df["ti_p90"] + p90(df, "clearances")
    df["aerials_p90"] = p90(df, "aerial_duels_won")
    df["gp_p90"] = p90(df, "goals_prevented")
    df["saves_p90"] = p90(df, "saves")
    if "appearances" in df.columns:
        apps = df["appearances"].replace(0, pd.NA)
    else:
        apps = (df["minutes_played"] / 90).round().clip(lower=1)
    df["cs_rate"] = (df["clean_sheet"].fillna(0) / apps).fillna(0)

    # Mevki bazli agirliklar: {metrik_kolonu: agirlik}
    WEIGHTS = {
        "F": {"ga_p90": 0.30, "xgxa_p90": 0.25, "bcc_p90": 0.10,
              "dribbles_p90": 0.10, "rating": 0.25},
        "M": {"xgxa_p90": 0.20, "kp_p90": 0.20, "ti_p90": 0.15,
              "accurate_passes_pct": 0.10, "rating": 0.35},
        "D": {"tic_p90": 0.30, "aerials_p90": 0.15, "accurate_passes_pct": 0.15,
              "xgxa_p90": 0.05, "rating": 0.35},
        "G": {"gp_p90": 0.30, "saves_p90": 0.15, "cs_rate": 0.15,
              "rating": 0.40},
    }

    frames = []
    for pos, weights in WEIGHTS.items():
        grp = df[df["position"] == pos].copy()
        if grp.empty:
            continue
        total_w = sum(weights.values())
        score = 0.0
        for col, w in weights.items():
            score = score + pct(grp[col].fillna(0)) * w
        grp["perf_score"] = (score / total_w).round(1)
        frames.append(grp)

    out = pd.concat(frames, ignore_index=True)

    cols = ["name", "age", "position", "team_name", "tournament_name",
            "market_value_eur", "perf_score", "rating",
            "ga_p90", "xgxa_p90", "kp_p90", "bcc_p90", "dribbles_p90",
            "ti_p90", "tic_p90", "aerials_p90", "accurate_passes_pct",
            "gp_p90", "saves_p90", "cs_rate", "minutes_played"]
    cols = [c for c in cols if c in out.columns]

    pos_order = {"F": 0, "M": 1, "D": 2, "G": 3}
    out = out.sort_values(
        ["position", "perf_score"],
        key=lambda s: s.map(pos_order) if s.name == "position" else s,
        ascending=[True, False],
    )[cols]

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_path = os.path.join(OUTPUT_DIR, "model_performance_u23.csv")
    out.to_csv(out_path, index=False, encoding="utf-8-sig")
    safe_print(f"Kaydedildi: {out_path} ({len(out)} oyuncu)")

    pos_names = {"F": "FORVET", "M": "ORTA SAHA", "D": "DEFANS", "G": "KALECI"}
    for pos in ["F", "M", "D", "G"]:
        top = out[out["position"] == pos].head(5)
        safe_print(f"\n=== {pos_names[pos]} (U23) - Ilk 5 ===")
        for _, r in top.iterrows():
            mv = r["market_value_eur"]
            mv_s = f"{mv/1e6:.1f}M" if pd.notna(mv) else "?"
            safe_print(
                f"  {r['perf_score']:5.1f}  {r['name']} ({r['age']:.0f}) - "
                f"{r['team_name']} [{r['tournament_name']}] MV:{mv_s}"
            )


if __name__ == "__main__":
    main()
