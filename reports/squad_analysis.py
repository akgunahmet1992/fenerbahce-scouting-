"""Fenerbahçe'nin (ya da --club ile verilen herhangi bir kulübün) mevcut
kadrosunu, Model 1'in (dünya geneline göre yüzdelik) skorlarıyla analiz eder:
hangi mevki grubunda güçlüyüz, hangisinde zayıfız, `fenerbahce_squad_needs`
tablosundaki önceliklerle karşılaştırır.

Not: `fenerbahce_squad_needs.position` alanına Model 1'in grup kodlarını
(GK, DC, FB, DM, MC, W, AMC, ST) yazman gerekiyor — böylece bu rapor
otomatik eşleşir.

Kullanım:
    python reports/squad_analysis.py --club "Fenerbahçe"
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from models.base import load_fm_players, load_weights  # noqa: E402
from models.model_attribute_weighted import score_players  # noqa: E402

WEAK_COVERAGE_THRESHOLD = 60.0
HIGH_PRIORITY = 4


def summarize_needs(squad_by_group: pd.DataFrame, needs: pd.DataFrame) -> pd.DataFrame:
    """Saf fonksiyon (DB'siz test edilebilir): ihtiyaç tablosunu kadro
    özetiyle birleştirip takviye gereken mevkileri işaretler."""
    needs_summary = needs.merge(
        squad_by_group, left_on="position", right_on="position_group", how="left"
    )
    needs_summary["best_percentile"] = needs_summary["best_percentile"].fillna(0)
    needs_summary["player_count"] = needs_summary["player_count"].fillna(0).astype(int)
    needs_summary["needs_reinforcement"] = (
        (needs_summary["priority"] >= HIGH_PRIORITY)
        & (needs_summary["best_percentile"] < WEAK_COVERAGE_THRESHOLD)
    )
    return needs_summary


def summarize_squad(club: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    df = load_fm_players()
    config = load_weights("weights_attribute.yaml")
    # Percentile'lar TÜM dünya oyuncu havuzuna göre hesaplanır ("kadromuzdaki
    # oyuncu global standartlara göre ne durumda?" sorusuna cevap verir).
    scored = score_players(df, config)

    squad = scored[scored["club"].fillna("") == club].copy()

    squad_by_group = (
        squad.groupby("position_group")
        .agg(
            player_count=("fm_player_id", "count"),
            best_percentile=("percentile", "max"),
            avg_percentile=("percentile", "mean"),
        )
        .reset_index()
    )

    try:
        needs = pd.read_sql("SELECT * FROM fenerbahce_squad_needs", get_engine())
    except Exception:
        needs = pd.DataFrame(columns=["position", "priority", "notes", "target_budget_eur"])

    needs_summary = summarize_needs(squad_by_group, needs)
    return squad.sort_values(["position_group", "percentile"], ascending=[True, False]), needs_summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Fenerbahçe kadro analizi")
    parser.add_argument("--club", default="Fenerbahçe", help="fm_players.club alanındaki tam isim")
    parser.add_argument("--output", help="Kadro detayını CSV/XLSX olarak kaydet")
    args = parser.parse_args()

    squad, needs_summary = summarize_squad(args.club)

    if squad.empty:
        print(
            f"'{args.club}' kulübüne ait oyuncu bulunamadı. fm_players.club alanındaki "
            "tam yazımı kontrol et (FM export'unda farklı olabilir, ör. 'Fenerbahce SK')."
        )
        return

    print(f"=== {args.club} kadro detayı (mevki grubu, global yüzdelik) ===")
    print(squad[["name", "age", "position_group", "raw_score", "percentile"]].to_string(index=False))

    if not needs_summary.empty:
        print(f"\n=== İhtiyaç önceliklerine göre durum ===")
        print(
            needs_summary[[
                "position", "priority", "player_count", "best_percentile",
                "avg_percentile", "needs_reinforcement", "notes",
            ]].to_string(index=False)
        )
        weak = needs_summary[needs_summary["needs_reinforcement"]]
        if not weak.empty:
            print(f"\nTakviye gereken yüksek öncelikli mevkiler: {', '.join(weak['position'])}")
    else:
        print(
            "\nfenerbahce_squad_needs tablosu boş — mevki önceliklerini doldurursan "
            "burada otomatik karşılaştırma göreceksin."
        )

    if args.output:
        if args.output.endswith(".xlsx"):
            squad.to_excel(args.output, index=False)
        else:
            squad.to_csv(args.output, index=False)
        print(f"\nKadro detayı kaydedildi: {args.output}")


if __name__ == "__main__":
    main()
