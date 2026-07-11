"""Model 1 - Attribute Weighted: geniş mevki gruplarına göre ağırlıklı
attribute ortalaması, grup içinde 0-100 yüzdelik dilime normalize edilir.

Kullanım:
    python models/model_attribute_weighted.py --position ST --top 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_fm_players, load_weights, normalize_percentile, weighted_attribute_score  # noqa: E402


def score_players(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Her oyuncu için, uygun olduğu her mevki grubunda bir satır üretir."""
    group_positions: dict[str, set[str]] = {
        group: set(codes) for group, codes in config["group_position_map"].items()
    }
    groups_weights = config["groups"]

    rows = []
    for _, player in df.iterrows():
        player_codes = player["position_codes"]
        for group, codes in group_positions.items():
            if not player_codes & codes:
                continue
            raw_score = weighted_attribute_score(player, groups_weights[group])
            if raw_score is None:
                continue
            rows.append({
                "fm_player_id": player["id"],
                "name": player["name"],
                "club": player.get("club"),
                "nationality": player.get("nationality"),
                "age": player.get("age"),
                "position_group": group,
                "raw_score": raw_score,
            })

    result = pd.DataFrame(rows)
    if result.empty:
        return result
    result["percentile"] = result.groupby("position_group")["raw_score"].transform(normalize_percentile)
    return result.sort_values(["position_group", "percentile"], ascending=[True, False])


def main() -> None:
    parser = argparse.ArgumentParser(description="Model 1: attribute-weighted oyuncu skorlama")
    parser.add_argument("--position", help="Sadece bu mevki grubunu göster (ör. ST, DC, AMC)")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--output", help="Sonucu CSV olarak kaydet (ör. reports/model1_output.csv)")
    args = parser.parse_args()

    config = load_weights("weights_attribute.yaml")
    df = load_fm_players()
    scored = score_players(df, config)

    if args.position:
        scored = scored[scored["position_group"] == args.position]

    display_cols = ["name", "club", "age", "position_group", "raw_score", "percentile"]
    top_n = scored.groupby("position_group").head(args.top) if not args.position else scored.head(args.top)
    print(top_n[display_cols].to_string(index=False))

    if args.output:
        scored.to_csv(args.output, index=False)
        print(f"\nTüm sonuçlar kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
