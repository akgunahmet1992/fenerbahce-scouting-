"""model_role_specific'i DB'siz, sentetik oyuncularla test eder.

Kullanım:
    python tests/smoke_test_model2.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_weights, parse_positions  # noqa: E402
from models.model_role_specific import ability_blend, best_role_per_player, score_players  # noqa: E402


def main() -> None:
    config = load_weights("weights_role_based.yaml")
    age_adj = config["age_adjustment"]

    # Genç oyuncu: PA'ya daha yakın olmalı. Yaşlı oyuncu: PA'dan bağımsız, CA'ya eşit.
    young_blend = ability_blend(current_ability=120, potential_ability=180, age=19, age_adjustment=age_adj)
    old_blend = ability_blend(current_ability=150, potential_ability=150, age=32, age_adjustment=age_adj)
    assert young_blend > 120, f"Genç oyuncunun blend'i PA'ya çekilmeli, geldi: {young_blend}"
    assert old_blend == 150.0
    print("ability_blend OK:", young_blend, old_blend)

    players = pd.DataFrame([
        {
            "id": 1, "name": "Young Poacher", "club": "Test FC", "nationality": "TUR", "age": 19,
            "positions": "ST (C)", "current_ability": 110, "potential_ability": 175,
            "finishing": 15, "off_the_ball": 14, "composure": 13, "anticipation": 13, "pace": 15, "first_touch": 12,
        },
        {
            "id": 2, "name": "Veteran Poacher", "club": "Test FC", "nationality": "TUR", "age": 33,
            "positions": "ST (C)", "current_ability": 150, "potential_ability": 150,
            "finishing": 18, "off_the_ball": 17, "composure": 16, "anticipation": 16, "pace": 12, "first_touch": 15,
        },
        {
            "id": 3, "name": "Deep Playmaker", "club": "Test FC", "nationality": "TUR", "age": 26,
            "positions": "M (C)", "current_ability": 140, "potential_ability": 140,
            "passing": 17, "vision": 17, "technique": 15, "decisions": 15, "composure": 14, "first_touch": 15,
        },
    ])
    players["position_codes"] = players["positions"].apply(parse_positions)

    scored = score_players(players, config)
    print(scored[["name", "role_name", "attribute_score", "ability_blend", "final_score"]].to_string(index=False))

    poacher_rows = scored[scored["role_name"] == "Poacher"]
    assert set(poacher_rows["name"]) == {"Young Poacher", "Veteran Poacher"}
    assert "Deep Playmaker" not in set(scored[scored["role_name"] == "Poacher"]["name"])

    best = best_role_per_player(scored)
    assert best.set_index("name").loc["Deep Playmaker", "role_name"] in (
        "Deep-Lying Playmaker (Support)", "Advanced Playmaker (Attack)",
    )

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
