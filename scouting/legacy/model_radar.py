# -*- coding: utf-8 -*-
"""U23 mevki-agirlikli radar skoru modeli.

Sofascore attribute radarindan (0-100) mevki grubu icinde yuzdelik
normalizasyon yapilarak agirlikli tek bir radar_score (0-100) uretir.
Cikti: scouting/output/model_radar_u23.csv + konsolda mevki basina ilk 5.
"""

import pandas as pd

# --- legacy/ klasorunden calisabilmek icin path ayari (otomatik eklendi) ---
import sys as _s
from pathlib import Path as _P
_s.path.insert(0, str(_P(__file__).resolve().parent.parent))         # scouting/
_s.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))  # proje koku
# --------------------------------------------------------------------------
from common import load_players, pct, OUTPUT_DIR

# Mevki bazli agirliklar (attr kolonu -> agirlik)
WEIGHTS = {
    "F": {
        "attr_attacking": 0.35,
        "attr_creativity": 0.20,
        "attr_technical": 0.20,
        "attr_tactical": 0.15,
        "attr_defending": 0.10,
    },
    "M": {
        "attr_creativity": 0.25,
        "attr_technical": 0.25,
        "attr_tactical": 0.20,
        "attr_attacking": 0.20,
        "attr_defending": 0.10,
    },
    "D": {
        "attr_defending": 0.35,
        "attr_tactical": 0.25,
        "attr_technical": 0.15,
        "attr_attacking": 0.10,
        "attr_creativity": 0.15,
    },
    "G": {
        "attr_gk_saves": 0.35,
        "attr_gk_anticipation": 0.20,
        "attr_gk_ball_distribution": 0.20,
        "attr_gk_aerial": 0.15,
        "attr_tactical": 0.10,
    },
}

BASE_COLS = [
    "name", "age", "position", "team_name", "tournament_name",
    "market_value_eur", "radar_score",
]


def build_scores() -> pd.DataFrame:
    df = load_players(min_minutes=450, max_age=23, require_attrs=True)

    parts = []
    for pos, weights in WEIGHTS.items():
        sub = df[df["position"] == pos].copy()
        if sub.empty:
            continue
        score = 0.0
        for col, w in weights.items():
            sub[col] = pd.to_numeric(sub[col], errors="coerce")
            score = score + pct(sub[col]) * w
        sub["radar_score"] = score.round(1)
        sub = sub[BASE_COLS + list(weights.keys())]
        sub = sub.sort_values("radar_score", ascending=False)
        parts.append(sub)

    return pd.concat(parts, ignore_index=True)


def safe_print(text: str) -> None:
    print(text.encode("ascii", "replace").decode())


def main() -> None:
    result = build_scores()

    out_path = OUTPUT_DIR / "model_radar_u23.csv"
    result.to_csv(out_path, index=False, encoding="utf-8-sig")
    safe_print(f"CSV yazildi: {out_path} ({len(result)} satir)")

    for pos in ["G", "D", "M", "F"]:
        top = result[result["position"] == pos].head(5)
        if top.empty:
            continue
        safe_print(f"\n=== {pos} - ilk 5 ===")
        view = top[["name", "age", "team_name", "tournament_name",
                    "market_value_eur", "radar_score"]]
        safe_print(view.to_string(index=False))


if __name__ == "__main__":
    main()
