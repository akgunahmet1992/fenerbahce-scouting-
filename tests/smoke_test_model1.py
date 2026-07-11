"""model_attribute_weighted.score_players()'ı DB'siz, sentetik oyuncularla test eder.

Kullanım:
    python tests/smoke_test_model1.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_weights, parse_positions  # noqa: E402
from models.model_attribute_weighted import score_players  # noqa: E402


def main() -> None:
    config = load_weights("weights_attribute.yaml")

    players = pd.DataFrame([
        {
            "id": 1, "name": "Elite Striker", "club": "Test FC", "nationality": "TUR", "age": 24,
            "positions": "ST (C)", "finishing": 18, "off_the_ball": 17, "composure": 16,
            "heading": 12, "dribbling": 15, "pace": 16, "strength": 13, "anticipation": 16,
        },
        {
            "id": 2, "name": "Average Striker", "club": "Test FC", "nationality": "TUR", "age": 24,
            "positions": "ST (C)", "finishing": 10, "off_the_ball": 11, "composure": 10,
            "heading": 10, "dribbling": 10, "pace": 10, "strength": 10, "anticipation": 10,
        },
        {
            "id": 3, "name": "Elite Centre-Back", "club": "Test FC", "nationality": "TUR", "age": 27,
            "positions": "D (C)", "marking": 17, "tackling": 16, "positioning": 17,
            "heading": 16, "strength": 15, "composure": 14, "anticipation": 15, "jumping_reach": 14, "passing": 12,
        },
    ])
    players["position_codes"] = players["positions"].apply(parse_positions)

    scored = score_players(players, config)
    print(scored.to_string(index=False))

    st_rows = scored[scored["position_group"] == "ST"].set_index("name")
    assert st_rows.loc["Elite Striker", "raw_score"] > st_rows.loc["Average Striker", "raw_score"]
    assert st_rows.loc["Elite Striker", "percentile"] == 100.0
    assert "Elite Centre-Back" not in st_rows.index, "CB'nin ST grubuna sızması beklenmiyordu"

    dc_rows = scored[scored["position_group"] == "DC"]
    assert len(dc_rows) == 1 and dc_rows.iloc[0]["name"] == "Elite Centre-Back"

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
