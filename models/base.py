"""Modeller (Model 1/2/3) arasında paylaşılan yardımcılar: mevki koduna
çevirme, 0-100 normalize, YAML ağırlık dosyası okuma, fm_players yükleme."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"

_POSITION_TOKEN_RE = re.compile(r"([A-Z]+)(?:\s*\(([RLC]+)\))?")

# Yan (R/L/C) alabilen hatlar; DM ve GK'nin yanı yoktur (tek kod).
_SIDED_LINES = {"D", "WB", "M", "AM", "ST"}


def parse_positions(raw: str | None) -> set[str]:
    """'D (RLC), WB (RL)' -> {'DR','DL','DC','WBR','WBL'} gibi mevki kodlarına çevirir."""
    if not raw or not isinstance(raw, str):
        return set()
    codes: set[str] = set()
    for token in raw.split(","):
        match = _POSITION_TOKEN_RE.search(token.strip())
        if not match:
            continue
        line, sides = match.groups()
        if line in _SIDED_LINES and sides:
            codes.update(f"{line}{side}" for side in sides)
        else:
            codes.add(line)
    return codes


def normalize_percentile(series: pd.Series) -> pd.Series:
    """Serideki değerleri 0-100 yüzdelik dilime çevirir (aykırı değerlere dayanıklı)."""
    if series.notna().sum() == 0:
        return pd.Series(0.0, index=series.index)
    return series.rank(pct=True, na_option="bottom") * 100


def load_weights(filename: str) -> dict:
    path = CONFIG_DIR / filename
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def load_fm_players() -> pd.DataFrame:
    engine = get_engine()
    df = pd.read_sql("SELECT * FROM fm_players", engine)
    df["position_codes"] = df["positions"].apply(parse_positions)
    return df


def weighted_attribute_score(row: pd.Series, weights: dict[str, float]) -> float | None:
    """Verilen attribute ağırlıklarıyla ağırlıklı ortalama puan (0-20 FM skalasında)."""
    total_weight = 0.0
    total_value = 0.0
    for attribute, weight in weights.items():
        value = row.get(attribute)
        if pd.isna(value):
            continue
        total_value += value * weight
        total_weight += weight
    if total_weight == 0:
        return None
    return total_value / total_weight
