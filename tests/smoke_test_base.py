"""models/base.py yardımcılarını DB'siz test eder.

Kullanım:
    python tests/smoke_test_base.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_weights, normalize_percentile, parse_positions, weighted_attribute_score  # noqa: E402


def main() -> None:
    assert parse_positions("D (RLC), WB (RL)") == {"DR", "DL", "DC", "WBR", "WBL"}
    assert parse_positions("ST (C)") == {"STC"}
    assert parse_positions("DM") == {"DM"}
    assert parse_positions("GK") == {"GK"}
    assert parse_positions(None) == set()
    print("parse_positions OK")

    series = pd.Series([10, 20, 30, 40, 50])
    pct = normalize_percentile(series)
    assert pct.iloc[0] < pct.iloc[-1]
    assert pct.max() == 100.0
    print("normalize_percentile OK:", pct.tolist())

    row = pd.Series({"finishing": 18, "off_the_ball": 16, "composure": 14})
    score = weighted_attribute_score(row, {"finishing": 3, "off_the_ball": 3, "composure": 2, "pace": 2})
    # pace eksik -> göz ardı edilmeli, sadece mevcut 3 attribute üzerinden ağırlıklı ortalama
    expected = (18 * 3 + 16 * 3 + 14 * 2) / (3 + 3 + 2)
    assert abs(score - expected) < 1e-9, f"{score} != {expected}"
    print("weighted_attribute_score OK:", score)

    for fname in ("weights_attribute.yaml", "weights_role_based.yaml", "weights_value.yaml"):
        cfg = load_weights(fname)
        assert cfg, f"{fname} boş döndü"
    print("load_weights OK (üç config dosyası da okunabiliyor)")

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
