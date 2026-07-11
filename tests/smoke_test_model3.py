"""model_value_for_money.score_players()'ı DB'siz, sentetik verilerle test eder.

Kullanım:
    python tests/smoke_test_model3.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_weights  # noqa: E402
from models.model_value_for_money import score_players  # noqa: E402


def main() -> None:
    config = load_weights("weights_value.yaml")

    role_scored = pd.DataFrame([
        {"fm_player_id": 1, "name": "Cheap Gem", "club": "A", "nationality": "TUR", "age": 23,
         "role_name": "Poacher", "final_score": 80.0},
        {"fm_player_id": 2, "name": "Expensive Twin", "club": "B", "nationality": "TUR", "age": 23,
         "role_name": "Poacher", "final_score": 80.0},
        {"fm_player_id": 3, "name": "Overpriced Star", "club": "C", "nationality": "TUR", "age": 30,
         "role_name": "Poacher", "final_score": 90.0},
    ])
    financials = pd.DataFrame([
        {"id": 1, "age": 23, "wage_eur": 20_000, "transfer_value_eur": 3_000_000},
        {"id": 2, "age": 23, "wage_eur": 500_000, "transfer_value_eur": 90_000_000},
        {"id": 3, "age": 30, "wage_eur": 400_000, "transfer_value_eur": 70_000_000},
    ])
    real_world = pd.DataFrame([
        {"fm_player_id": 1, "real_world_percentile": 90.0},
        # 2 ve 3 eşleşmemiş -> nötr (missing_real_world_percentile) atanmalı
    ])

    scored = score_players(role_scored, financials, real_world, config)
    print(scored[[
        "name", "final_score", "real_world_percentile", "wage_percentile",
        "value_percentile", "value_for_money_score",
    ]].to_string(index=False))

    by_name = scored.set_index("name")
    assert by_name.loc["Cheap Gem", "real_world_percentile"] == 90.0
    assert by_name.loc["Expensive Twin", "real_world_percentile"] == config["missing_real_world_percentile"]

    assert by_name.loc["Cheap Gem", "value_for_money_score"] > by_name.loc["Expensive Twin", "value_for_money_score"], (
        "Aynı temel skora sahip ama çok daha ucuz + gerçek dünyada iyi performans gösteren oyuncu "
        "daha yüksek value-for-money almalı"
    )
    assert by_name.loc["Cheap Gem", "value_for_money_score"] > by_name.loc["Overpriced Star", "value_for_money_score"], (
        "Ucuz oyuncu, biraz daha yüksek final_score'a sahip ama çok pahalı yıldızdan verimlilikte önde olmalı"
    )

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
