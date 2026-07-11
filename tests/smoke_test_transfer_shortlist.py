"""transfer_shortlist.filter_candidates()'ı DB'siz, sentetik verilerle test eder.

Kullanım:
    python tests/smoke_test_transfer_shortlist.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reports.transfer_shortlist import filter_by_verified_ids, filter_candidates  # noqa: E402


def main() -> None:
    combined = pd.DataFrame([
        {"fm_player_id": 1, "name": "Already Ours", "club": "Fenerbahçe", "age": 24,
         "wage_eur": 50_000, "transfer_value_eur": 5_000_000,
         "model1_group": "ST", "model1_score": 90.0, "model2_role": "Poacher", "model2_score": 88.0,
         "model3_role": "Poacher", "model3_score": 85.0, "consensus_score": 87.7},
        {"fm_player_id": 2, "name": "Affordable Target", "club": "Rival FC", "age": 23,
         "wage_eur": 30_000, "transfer_value_eur": 8_000_000,
         "model1_group": "ST", "model1_score": 80.0, "model2_role": "Poacher", "model2_score": 82.0,
         "model3_role": "Poacher", "model3_score": 91.0, "consensus_score": 84.3},
        {"fm_player_id": 3, "name": "Too Expensive", "club": "Big Club", "age": 27,
         "wage_eur": 900_000, "transfer_value_eur": 90_000_000,
         "model1_group": "ST", "model1_score": 95.0, "model2_role": "Poacher", "model2_score": 96.0,
         "model3_role": "Poacher", "model3_score": 60.0, "consensus_score": 83.7},
        {"fm_player_id": 4, "name": "Wrong Position", "club": "Other FC", "age": 22,
         "wage_eur": 20_000, "transfer_value_eur": 4_000_000,
         "model1_group": "DC", "model1_score": 85.0, "model2_role": "Ball-Playing Defender (Defend)",
         "model2_score": 85.0, "model3_role": "Ball-Playing Defender (Defend)", "model3_score": 85.0,
         "consensus_score": 85.0},
    ])

    shortlist = filter_candidates(
        combined, exclude_club="Fenerbahçe", position="ST", max_age=25, max_value=10_000_000,
    )
    print(shortlist[["name", "age", "transfer_value_eur", "consensus_score"]].to_string(index=False))

    names = list(shortlist["name"])
    assert names == ["Affordable Target"], f"Beklenen sadece 'Affordable Target', gelen: {names}"

    # --require-transfermarkt-match: sadece scraper.py'nin doğruladığı id'ler kalsın (regen eleme)
    verified_ids = {2, 4}  # ör: 'Affordable Target' ve 'Wrong Position' Transfermarkt'ta doğrulandı
    unfiltered = combined[combined["club"] != "Fenerbahçe"]
    verified_only = filter_by_verified_ids(unfiltered, verified_ids)
    verified_names = set(verified_only["name"])
    assert verified_names == {"Affordable Target", "Wrong Position"}, (
        f"Sadece doğrulanmış id'ler kalmalıydı, gelen: {verified_names}"
    )
    assert "Too Expensive" not in verified_names, "Doğrulanmamış (regen olabilecek) oyuncu elenmeliydi"
    print("\nfilter_by_verified_ids OK:", verified_names)

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
