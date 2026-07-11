"""Fenerbahçe (ya da --exclude-club ile verilen kulüp) dışındaki oyunculardan,
mevki/yaş/bütçe filtreleriyle ve üç modelin `consensus_score`'una göre
sıralanmış bir transfer aday listesi üretir.

Kullanım:
    python reports/transfer_shortlist.py --position ST --max-age 26 --max-value 25000000 --top 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from models.compare_models import build_comparison  # noqa: E402


def load_verified_fm_player_ids(engine) -> set[int]:
    """etl/scraper.py --save-to-db ile doğrulanmış (match_method=
    'transfermarkt_search') fm_player_id'lerin kümesini döner."""
    df = pd.read_sql(
        "SELECT DISTINCT fm_player_id FROM player_map WHERE match_method = 'transfermarkt_search'",
        engine,
    )
    return set(df["fm_player_id"])


def filter_by_verified_ids(df: pd.DataFrame, verified_ids: set[int]) -> pd.DataFrame:
    """Saf fonksiyon: sadece Transfermarkt'ta doğrulanmış (regen olmayan)
    oyuncuları bırakır. Hiç doğrulama yapılmamış (kontrol edilmemiş) oyuncular
    da elenir — bu yüzden bu filtre sadece scraper.py --save-to-db ile
    doğrulama yapılmış adaylar için anlamlıdır."""
    return df[df["fm_player_id"].isin(verified_ids)]


def filter_candidates(
    combined: pd.DataFrame,
    exclude_club: str | None = None,
    position: str | None = None,
    max_age: float | None = None,
    min_age: float | None = None,
    max_wage: float | None = None,
    max_value: float | None = None,
) -> pd.DataFrame:
    """Saf fonksiyon (DB'siz test edilebilir): compare_models çıktısına
    kulüp/mevki/yaş/bütçe filtrelerini uygular."""
    df = combined.copy()

    if exclude_club:
        df = df[df["club"].fillna("") != exclude_club]
    if position:
        df = df[
            (df["model1_group"] == position)
            | (df["model2_role"].fillna("").str.contains(position, case=False))
        ]
    if max_age is not None:
        df = df[df["age"].fillna(999) <= max_age]
    if min_age is not None:
        df = df[df["age"].fillna(0) >= min_age]
    if max_wage is not None:
        df = df[df["wage_eur"].notna() & (df["wage_eur"] <= max_wage)]
    if max_value is not None:
        df = df[df["transfer_value_eur"].notna() & (df["transfer_value_eur"] <= max_value)]

    return df.sort_values("consensus_score", ascending=False)


def main() -> None:
    parser = argparse.ArgumentParser(description="Transfer aday listesi")
    parser.add_argument("--exclude-club", default="Fenerbahçe")
    parser.add_argument("--position", help="Model 1 grubu (GK, DC, FB, DM, MC, W, AMC, ST) ya da rol adı içeren kelime")
    parser.add_argument("--max-age", type=float)
    parser.add_argument("--min-age", type=float)
    parser.add_argument("--max-wage", type=float, help="EUR cinsinden azami maaş")
    parser.add_argument("--max-value", type=float, help="EUR cinsinden azami piyasa değeri")
    parser.add_argument("--top", type=int, default=25)
    parser.add_argument("--output", help="Sonucu CSV/XLSX olarak kaydet")
    parser.add_argument(
        "--require-transfermarkt-match", action="store_true",
        help="Sadece etl/scraper.py --save-to-db ile Transfermarkt'ta doğrulanmış oyuncuları göster (regen'leri eler)",
    )
    args = parser.parse_args()

    combined = build_comparison()
    shortlist = filter_candidates(
        combined,
        exclude_club=args.exclude_club, position=args.position,
        max_age=args.max_age, min_age=args.min_age,
        max_wage=args.max_wage, max_value=args.max_value,
    )

    if args.require_transfermarkt_match:
        verified_ids = load_verified_fm_player_ids(get_engine())
        shortlist = filter_by_verified_ids(shortlist, verified_ids)

    display_cols = [
        "name", "club", "age", "wage_eur", "transfer_value_eur",
        "model1_group", "model1_score", "model2_role", "model2_score",
        "model3_role", "model3_score", "consensus_score",
    ]
    print(shortlist[display_cols].head(args.top).to_string(index=False))

    if args.output:
        if args.output.endswith(".xlsx"):
            shortlist.to_excel(args.output, index=False)
        else:
            shortlist.to_csv(args.output, index=False)
        print(f"\nTüm sonuçlar kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
