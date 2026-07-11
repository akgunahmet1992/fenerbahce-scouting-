"""compare_models.combine_scores()'u DB'siz, sentetik verilerle test eder.

Kullanım:
    python tests/smoke_test_compare_models.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.compare_models import combine_scores  # noqa: E402


def main() -> None:
    base_info = pd.DataFrame([
        {"fm_player_id": 1, "name": "Consensus Star", "club": "A", "nationality": "TUR", "age": 24},
        {"fm_player_id": 2, "name": "Model Disagreement", "club": "B", "nationality": "TUR", "age": 24},
        {"fm_player_id": 3, "name": "Only In Model1", "club": "C", "nationality": "TUR", "age": 24},
    ])
    m1_best = pd.DataFrame([
        {"fm_player_id": 1, "model1_group": "ST", "model1_score": 95.0},
        {"fm_player_id": 2, "model1_group": "ST", "model1_score": 90.0},
        {"fm_player_id": 3, "model1_group": "ST", "model1_score": 60.0},
    ])
    m2_best = pd.DataFrame([
        {"fm_player_id": 1, "model2_role": "Poacher", "model2_score": 92.0},
        {"fm_player_id": 2, "model2_role": "Poacher", "model2_score": 20.0},
    ])
    m3_best = pd.DataFrame([
        {"fm_player_id": 1, "model3_role": "Poacher", "model3_score": 97.0},
        {"fm_player_id": 2, "model3_role": "Poacher", "model3_score": 15.0},
    ])

    combined = combine_scores(base_info, m1_best, m2_best, m3_best)
    print(combined.to_string(index=False))

    by_name = combined.set_index("name")
    assert by_name.loc["Consensus Star", "models_available"] == 3
    assert by_name.loc["Only In Model1", "models_available"] == 1
    assert by_name.loc["Consensus Star", "score_spread"] < by_name.loc["Model Disagreement", "score_spread"], (
        "Model Disagreement'ın modeller arası yayılımı Consensus Star'dan büyük olmalı"
    )
    assert combined.iloc[0]["name"] == "Consensus Star", "En yüksek consensus_score Consensus Star'a ait olmalı"

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
