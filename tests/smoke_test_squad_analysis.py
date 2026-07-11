"""squad_analysis.summarize_needs()'i DB'siz, sentetik verilerle test eder.

Kullanım:
    python tests/smoke_test_squad_analysis.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from reports.squad_analysis import summarize_needs  # noqa: E402


def main() -> None:
    squad_by_group = pd.DataFrame([
        {"position_group": "ST", "player_count": 2, "best_percentile": 85.0, "avg_percentile": 70.0},
        {"position_group": "DC", "player_count": 1, "best_percentile": 40.0, "avg_percentile": 40.0},
        # DM grubunda hiç oyuncu yok -> needs tablosunda görünürse NaN'dan 0'a düşmeli
    ])
    needs = pd.DataFrame([
        {"position": "ST", "priority": 5, "notes": "santrfor", "target_budget_eur": 20_000_000},
        {"position": "DC", "priority": 5, "notes": "stoper", "target_budget_eur": 15_000_000},
        {"position": "DM", "priority": 2, "notes": "yedek", "target_budget_eur": 5_000_000},
        {"position": "AMC", "priority": 5, "notes": "10 numara", "target_budget_eur": 10_000_000},
    ])

    summary = summarize_needs(squad_by_group, needs)
    print(summary.to_string(index=False))

    by_pos = summary.set_index("position")
    assert not by_pos.loc["ST", "needs_reinforcement"], "ST'de zaten 85 percentile'lık oyuncu var, takviye gerekmemeli"
    assert by_pos.loc["DC", "needs_reinforcement"], "DC yüksek öncelikli ve zayıf (40 percentile), takviye gerekmeli"
    assert by_pos.loc["AMC", "needs_reinforcement"], "AMC'de hiç oyuncu yok ve yüksek öncelikli, takviye gerekmeli"
    assert not by_pos.loc["DM", "needs_reinforcement"], "DM düşük öncelikli, takviye gerekmemeli (öncelik eşiğin altında)"
    assert by_pos.loc["AMC", "player_count"] == 0

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
