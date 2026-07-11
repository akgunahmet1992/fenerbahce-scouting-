"""Veri kalitesi denetimi (Blueprint Gün 4, S4/S5 altyapısının sağlaması).

DB'deki `players` tablosunun sağlığını raporlar: sezon/lig dağılımı, yeni
gelişmiş alanların NULL oranı, yinelenen anahtar, aykırı değerler, Understat
eşleşme oranı. SALT-OKUNUR — hiçbir şeyi değiştirmez/silmez.

Kullanım:
    python etl/data_quality.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

# sql/002_add_advanced_stats.sql ile eklenen gelişmiş alanlar
NEW_COLUMNS = [
    "accurate_long_balls", "total_crosses", "accurate_crosses", "passes_own_half",
    "passes_opp_half", "pass_to_assist", "total_duels_won", "ground_duels_won",
    "ball_recovery", "possession_won_att_third", "dispossessed", "fouls", "offsides",
    "error_lead_to_shot", "error_lead_to_goal", "penalty_won", "penalty_conceded",
    "shots_inside_box", "goals_inside_box", "headed_goals", "hit_woodwork",
    "high_claims", "punches", "penalties_saved", "runs_out", "accurate_goal_kicks",
    "understat_xg", "understat_npxg", "understat_xa",
]

TOP5 = ("Premier League", "LaLiga", "Serie A", "Bundesliga", "Ligue 1")


def s(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def main() -> None:
    engine = get_engine()
    total = int(pd.read_sql("SELECT COUNT(*) n FROM players", engine)["n"][0])
    s(f"Toplam satir: {total}")
    if total == 0:
        s("DB bos - once scraper calistirilmali."); return

    s("\n=== Sezon/Lig dagilimi ===")
    dist = pd.read_sql(
        "SELECT tournament_name, season_label, COUNT(*) n, "
        "SUM(minutes_played >= 450) AS oynamis "
        "FROM players GROUP BY tournament_name, season_label "
        "ORDER BY tournament_name, season_label", engine)
    s(dist.to_string(index=False))
    n_seasons = dist["season_label"].nunique()
    s(f"\n(toplam {n_seasons} farkli sezon etiketi - 3 bekleniyor: 23/24, 24/25, 25/26)")

    s("\n=== Yeni gelismis alanlarda NULL orani (min 450 dk oynayanlarda) ===")
    played = pd.read_sql("SELECT * FROM players WHERE minutes_played >= 450", engine)
    s(f"(taban: {len(played)} satir)")
    for col in NEW_COLUMNS:
        if col not in played.columns:
            s(f"  {col:26} KOLON YOK (sql/002_add_advanced_stats.sql calistirilmadi mi?)")
            continue
        null_pct = played[col].isna().mean() * 100
        flag = "  <-- yuksek NULL, incele" if null_pct > 40 else ""
        s(f"  {col:26} NULL %{null_pct:5.1f}{flag}")

    s("\n=== Yinelenen anahtar kontrolu (sofascore_id, tournament_id, season_id) ===")
    dup = pd.read_sql(
        "SELECT sofascore_id, tournament_id, season_id, COUNT(*) n FROM players "
        "GROUP BY sofascore_id, tournament_id, season_id HAVING COUNT(*) > 1", engine)
    s(f"  {len(dup)} yinelenen anahtar (0 olmali - tabloda UNIQUE KEY var)")

    s("\n=== Aykiri deger taramasi ===")
    checks = [
        ("rating disi [0,10]", "rating < 0 OR rating > 10"),
        ("negatif dakika", "minutes_played < 0"),
        ("negatif gol", "goals < 0"),
        ("pass% disi [0,100]", "accurate_passes_pct < 0 OR accurate_passes_pct > 100"),
        ("yas disi [14,45]", "age < 14 OR age > 45"),
        ("gelecek dogum tarihi", "date_of_birth > CURDATE()"),
    ]
    for label, cond in checks:
        try:
            n = int(pd.read_sql(f"SELECT COUNT(*) n FROM players WHERE {cond}", engine)["n"][0])
        except Exception as exc:  # noqa: BLE001
            n = None
            s(f"  {label:24} sorgu hatasi: {exc}")
            continue
        flag = "  <-- INCELE" if n > 0 else ""
        s(f"  {label:24} {n}{flag}")

    s("\n=== Understat eslesme orani (top-5 lig, min 450 dk) ===")
    us = pd.read_sql(
        f"SELECT tournament_name, COUNT(*) n, SUM(understat_matched = 1) matched "
        f"FROM players WHERE minutes_played >= 450 AND tournament_name IN "
        f"({','.join(['%s'] * len(TOP5))}) GROUP BY tournament_name",
        engine, params=TOP5)
    if us.empty:
        s("  (henuz veri yok - top-5 lig cekilmemis ya da enrich_understat.py calismadi)")
    else:
        us["matched"] = us["matched"].fillna(0)
        us["oran_%"] = (us["matched"] / us["n"] * 100).round(1)
        s(us.to_string(index=False))

    s("\nBitti.")


if __name__ == "__main__":
    main()
