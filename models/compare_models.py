"""Model 1, 2 ve 3'ü tek bir oyuncu bazlı tabloda birleştirir: her oyuncunun
üç modelde de en iyi çıktığı grup/rol ve skor yan yana gösterilir, ayrıca
modellerin ne kadar hemfikir olduğunu gösteren bir "score_spread" (yayılım)
hesaplanır — düşük yayılım = modeller hemfikir, yüksek yayılım = ayrışma.

Kullanım:
    python models/compare_models.py --top 30
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_fm_players, load_weights  # noqa: E402
from models.model_attribute_weighted import score_players as score_model1  # noqa: E402
from models.model_role_specific import best_role_per_player, score_players as score_model2  # noqa: E402
from models.model_value_for_money import load_real_world_percentiles, score_players as score_model3  # noqa: E402


def combine_scores(
    base_info: pd.DataFrame, m1_best: pd.DataFrame, m2_best: pd.DataFrame, m3_best: pd.DataFrame,
) -> pd.DataFrame:
    """Üç modelin 'en iyi' satırlarını fm_player_id üzerinden birleştirir ve
    consensus_score / score_spread hesaplar (DB'siz test edilebilir saf fonksiyon)."""
    combined = (
        base_info
        .merge(m1_best, on="fm_player_id", how="left")
        .merge(m2_best, on="fm_player_id", how="left")
        .merge(m3_best, on="fm_player_id", how="left")
    )

    score_cols = ["model1_score", "model2_score", "model3_score"]
    combined["consensus_score"] = combined[score_cols].mean(axis=1, skipna=True)
    combined["models_available"] = combined[score_cols].notna().sum(axis=1)
    combined["score_spread"] = combined[score_cols].max(axis=1) - combined[score_cols].min(axis=1)

    return combined.sort_values("consensus_score", ascending=False)


def build_comparison(min_match_confidence: float = 85.0) -> pd.DataFrame:
    df = load_fm_players()
    info_cols = ["id", "name", "club", "nationality", "age", "positions", "wage_eur", "transfer_value_eur"]
    base_info = df[info_cols].rename(columns={"id": "fm_player_id"})

    m1_config = load_weights("weights_attribute.yaml")
    m1 = score_model1(df, m1_config)
    m1_best = (
        m1.loc[m1.groupby("fm_player_id")["percentile"].idxmax()]
        [["fm_player_id", "position_group", "percentile"]]
        .rename(columns={"position_group": "model1_group", "percentile": "model1_score"})
    )

    m2_config = load_weights("weights_role_based.yaml")
    m2 = score_model2(df, m2_config)
    m2_best_all = best_role_per_player(m2)
    m2_best = m2_best_all[["fm_player_id", "role_name", "final_score"]].rename(
        columns={"role_name": "model2_role", "final_score": "model2_score"}
    )

    m3_config = load_weights("weights_value.yaml")
    real_world = load_real_world_percentiles(m3_config, min_match_confidence)
    financials = df[["id", "age", "wage_eur", "transfer_value_eur"]]
    m3 = score_model3(m2, financials, real_world, m3_config)
    m3_best = (
        m3.loc[m3.groupby("fm_player_id")["value_for_money_score"].idxmax()]
        [["fm_player_id", "role_name", "value_for_money_score"]]
        .rename(columns={"role_name": "model3_role", "value_for_money_score": "model3_score"})
    )

    return combine_scores(base_info, m1_best, m2_best, m3_best)


def main() -> None:
    parser = argparse.ArgumentParser(description="Model 1/2/3 karşılaştırma tablosu")
    parser.add_argument("--top", type=int, default=30)
    parser.add_argument("--min-models", type=int, default=1, help="En az kaç modelde skoru olsun")
    parser.add_argument("--output", help="Sonucu CSV/XLSX olarak kaydet")
    args = parser.parse_args()

    combined = build_comparison()
    combined = combined[combined["models_available"] >= args.min_models]

    display_cols = [
        "name", "club", "age", "model1_group", "model1_score",
        "model2_role", "model2_score", "model3_role", "model3_score",
        "consensus_score", "score_spread",
    ]
    print(combined[display_cols].head(args.top).to_string(index=False))

    if args.output:
        if args.output.endswith(".xlsx"):
            combined.to_excel(args.output, index=False)
        else:
            combined.to_csv(args.output, index=False)
        print(f"\nTüm sonuçlar kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
