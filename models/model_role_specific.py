"""Model 2 - Role-Specific: FM topluluğunda bilinen rol/duty attribute
ağırlık matrisleri + CA/PA (current/potential ability) karışımı, yaşa göre
ayarlanmış. Her oyuncu, uygun olduğu her rol için ayrı puanlanır.

Kullanım:
    python models/model_role_specific.py --role "Poacher" --top 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from models.base import load_fm_players, load_weights, normalize_percentile, weighted_attribute_score  # noqa: E402


def potential_weight_for_age(age: float | None, age_adjustment: dict) -> float:
    if age is None or pd.isna(age):
        return age_adjustment["25_to_29_potential_weight"]
    if age < 21:
        return age_adjustment["under_21_potential_weight"]
    if age <= 24:
        return age_adjustment["21_to_24_potential_weight"]
    if age <= 29:
        return age_adjustment["25_to_29_potential_weight"]
    return age_adjustment["over_29_potential_weight"]


def ability_blend(current_ability, potential_ability, age, age_adjustment: dict) -> float | None:
    if pd.isna(current_ability):
        return None
    if pd.isna(potential_ability):
        return float(current_ability)
    weight = potential_weight_for_age(age, age_adjustment)
    return current_ability * (1 - weight) + potential_ability * weight


def score_players(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    age_adjustment = config["age_adjustment"]
    combo_weights = config["combination_weights"]

    rows = []
    for _, player in df.iterrows():
        player_codes = player["position_codes"]
        blend = ability_blend(
            player.get("current_ability"), player.get("potential_ability"),
            player.get("age"), age_adjustment,
        )
        for role in config["roles"]:
            role_codes = set(role["positions"])
            if not player_codes & role_codes:
                continue
            attribute_score = weighted_attribute_score(player, role["key_attributes"])
            if attribute_score is None:
                continue
            rows.append({
                "fm_player_id": player["id"],
                "name": player["name"],
                "club": player.get("club"),
                "nationality": player.get("nationality"),
                "age": player.get("age"),
                "role_name": role["name"],
                "attribute_score": attribute_score,
                "ability_blend": blend,
            })

    result = pd.DataFrame(rows)
    if result.empty:
        return result

    result["attribute_percentile"] = result.groupby("role_name")["attribute_score"].transform(normalize_percentile)
    result["ability_percentile"] = result.groupby("role_name")["ability_blend"].transform(normalize_percentile)
    result["final_score"] = (
        result["attribute_percentile"] * combo_weights["attribute_fit"]
        + result["ability_percentile"] * combo_weights["ability_blend"]
    )
    return result.sort_values(["role_name", "final_score"], ascending=[True, False])


def best_role_per_player(scored: pd.DataFrame) -> pd.DataFrame:
    """Her oyuncunun en iyi uyduğu tek rolü (en yüksek final_score) döner."""
    if scored.empty:
        return scored
    idx = scored.groupby("fm_player_id")["final_score"].idxmax()
    return scored.loc[idx].sort_values("final_score", ascending=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Model 2: role-specific oyuncu skorlama")
    parser.add_argument("--role", help="Sadece bu rolü göster (ör. 'Poacher')")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--output", help="Sonucu CSV olarak kaydet")
    args = parser.parse_args()

    config = load_weights("weights_role_based.yaml")
    df = load_fm_players()
    scored = score_players(df, config)

    if args.role:
        scored = scored[scored["role_name"] == args.role]

    display_cols = ["name", "club", "age", "role_name", "attribute_score", "ability_blend", "final_score"]
    top_n = scored.groupby("role_name").head(args.top) if not args.role else scored.head(args.top)
    print(top_n[display_cols].to_string(index=False))

    if args.output:
        scored.to_csv(args.output, index=False)
        print(f"\nTüm sonuçlar kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
