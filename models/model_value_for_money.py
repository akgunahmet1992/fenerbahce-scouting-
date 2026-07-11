"""Model 3 - Value-for-Money: Model 2'nin rol skorunu gerçek dünya
performansıyla (varsa) doğrulayıp, maaş/piyasa değerine bölerek bütçe
verimliliği sıralaması üretir.

Kullanım:
    python models/model_value_for_money.py --role "Poacher" --top 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from models.base import load_fm_players, load_weights, normalize_percentile  # noqa: E402
from models.model_role_specific import score_players as score_role_players  # noqa: E402


def load_real_world_percentiles(config: dict, min_confidence: float = 85.0) -> pd.DataFrame:
    """Her eşleşmiş fm_player_id için 0-100 gerçek dünya performans yüzdeliği."""
    engine = get_engine()
    query = """
        SELECT pm.fm_player_id, rws.minutes, rws.goals, rws.assists, rws.xg, rws.xa
        FROM player_map pm
        JOIN real_world_stats rws ON rws.id = pm.real_world_stat_id
        WHERE pm.match_confidence >= %(min_confidence)s
    """
    df = pd.read_sql(query, engine, params={"min_confidence": min_confidence})
    if df.empty:
        return pd.DataFrame(columns=["fm_player_id", "real_world_percentile"])

    min_minutes = config["real_world_min_minutes"]
    df = df[df["minutes"].fillna(0) >= min_minutes].copy()
    if df.empty:
        return pd.DataFrame(columns=["fm_player_id", "real_world_percentile"])

    actual = df["goals"].fillna(0) + df["assists"].fillna(0)
    expected = df["xg"].fillna(0) + df["xa"].fillna(0)
    df["per90"] = ((actual + expected) / 2) / df["minutes"] * 90

    per_player = df.groupby("fm_player_id")["per90"].mean().reset_index()
    per_player["real_world_percentile"] = normalize_percentile(per_player["per90"])
    return per_player[["fm_player_id", "real_world_percentile"]]


def _age_multiplier(age: float | None, age_mult: dict) -> float:
    if age is None or pd.isna(age):
        return age_mult["26_to_29"]
    if age < 21:
        return age_mult["under_21"]
    if age <= 25:
        return age_mult["21_to_25"]
    if age <= 29:
        return age_mult["26_to_29"]
    return age_mult["over_29"]


def _efficiency_percentile(
    score: pd.Series, financial: pd.Series, weight: float, age_mult: pd.Series, missing_percentile: float,
) -> pd.Series:
    raw = score / (financial ** weight) * age_mult
    raw = raw.where(financial.notna() & (financial > 0))
    percentile = normalize_percentile(raw)
    return percentile.where(raw.notna(), missing_percentile)


def score_players(role_scored: pd.DataFrame, financials: pd.DataFrame, real_world: pd.DataFrame, config: dict) -> pd.DataFrame:
    """`role_scored`: model_role_specific.score_players() çıktısı.
    `financials`: fm_players'tan id/age/wage_eur/transfer_value_eur.
    """
    df = role_scored.merge(financials, left_on="fm_player_id", right_on="id", how="left", suffixes=("", "_fin"))
    df = df.merge(real_world, on="fm_player_id", how="left")
    df["real_world_percentile"] = df["real_world_percentile"].fillna(config["missing_real_world_percentile"])

    rw_weight = config["real_world_bonus_weight"]
    df["score_with_rw"] = df["final_score"] * (1 - rw_weight) + df["real_world_percentile"] * rw_weight

    df["age_multiplier"] = df["age"].apply(lambda a: _age_multiplier(a, config["age_multiplier"]))

    df["wage_percentile"] = _efficiency_percentile(
        df["score_with_rw"], df["wage_eur"], config["wage_efficiency_weight"],
        df["age_multiplier"], config["missing_financial_percentile"],
    )
    df["value_percentile"] = _efficiency_percentile(
        df["score_with_rw"], df["transfer_value_eur"], config["value_efficiency_weight"],
        df["age_multiplier"], config["missing_financial_percentile"],
    )
    df["value_for_money_score"] = (df["wage_percentile"] + df["value_percentile"]) / 2

    return df.sort_values(["role_name", "value_for_money_score"], ascending=[True, False])


def main() -> None:
    parser = argparse.ArgumentParser(description="Model 3: value-for-money oyuncu skorlama")
    parser.add_argument("--role", help="Sadece bu rolü göster")
    parser.add_argument("--top", type=int, default=20)
    parser.add_argument("--min-match-confidence", type=float, default=85.0)
    parser.add_argument("--output", help="Sonucu CSV olarak kaydet")
    args = parser.parse_args()

    role_config = load_weights("weights_role_based.yaml")
    value_config = load_weights("weights_value.yaml")

    df = load_fm_players()
    role_scored = score_role_players(df, role_config)
    financials = df[["id", "age", "wage_eur", "transfer_value_eur"]]
    real_world = load_real_world_percentiles(value_config, args.min_match_confidence)

    scored = score_players(role_scored, financials, real_world, value_config)

    if args.role:
        scored = scored[scored["role_name"] == args.role]

    display_cols = [
        "name", "club", "age", "role_name", "final_score",
        "real_world_percentile", "value_for_money_score",
    ]
    top_n = scored.groupby("role_name").head(args.top) if not args.role else scored.head(args.top)
    print(top_n[display_cols].to_string(index=False))

    if args.output:
        scored.to_csv(args.output, index=False)
        print(f"\nTüm sonuçlar kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
