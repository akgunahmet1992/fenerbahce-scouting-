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


def check_match_tables(engine, quick: bool = False) -> list[str]:
    """Maç tabloları sağlık kontrolü (WP1.4 / tek_komut S3). SERT sorunları
    liste olarak döner (boş liste = temiz); bilgi satırlarını konsola basar."""
    problems: list[str] = []
    cnt = {}
    for t in ("matches", "team_matches", "player_matches", "incidents"):
        cnt[t] = int(pd.read_sql(f"SELECT COUNT(*) n FROM {t}", engine)["n"][0])
    s("\n=== MAC TABLOLARI ===")
    s(f"  satirlar: {cnt}")
    if cnt["matches"] == 0:
        problems.append("matches tablosu bos (S2/match_scraper kosulmadi mi?)")
        return problems
    fin = pd.read_sql(
        "SELECT COUNT(*) n, SUM(lineups_fetched_at IS NULL) l, "
        "SUM(stats_fetched_at IS NULL) st, SUM(incidents_fetched_at IS NULL) i "
        "FROM matches WHERE status='finished'", engine).iloc[0]
    s(f"  bitmis mac: {int(fin['n'])} | detay bekleyen: lineups={int(fin['l'] or 0)} "
      f"stats={int(fin['st'] or 0)} incidents={int(fin['i'] or 0)}")
    ppm = pd.read_sql(
        "SELECT match_id, COUNT(*) n FROM player_matches GROUP BY match_id", engine)
    if len(ppm):
        s(f"  mac basina oyuncu: min={int(ppm['n'].min())} "
          f"ort={ppm['n'].mean():.1f} max={int(ppm['n'].max())}")
        kotu = int(((ppm["n"] < 20) | (ppm["n"] > 44)).sum())
        if kotu > max(2, len(ppm) * 0.02):
            problems.append(f"{kotu} macta oyuncu sayisi 20-44 disi (lineup parse?)")
    if cnt["player_matches"]:
        nullr = pd.read_sql(
            "SELECT AVG(rating IS NULL) r FROM player_matches", engine)["r"][0]
        s(f"  player_matches rating NULL orani: %{float(nullr or 0) * 100:.1f}")
    orphan = int(pd.read_sql(
        "SELECT COUNT(*) n FROM player_matches pm LEFT JOIN matches m "
        "ON m.match_id=pm.match_id WHERE m.match_id IS NULL", engine)["n"][0])
    if orphan:
        problems.append(f"{orphan} sahipsiz player_matches satiri")
    cov = pd.read_sql(
        "SELECT COALESCE(l.name, CAST(m.tournament_id AS CHAR)) lig, "
        "m.season_label sezon, COUNT(*) mac FROM matches m "
        "LEFT JOIN leagues_dim l ON l.tournament_id=m.tournament_id "
        "WHERE m.status='finished' GROUP BY lig, sezon ORDER BY lig, sezon", engine)
    s("  kapsama (bitmis mac, lig x sezon):")
    s(cov.to_string(index=False))
    return problems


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

    try:
        for pr in check_match_tables(engine):
            s(f"  !! {pr}")
    except Exception as exc:  # noqa: BLE001 — maç tabloları henüz yoksa kırılma
        s(f"  (mac tablolari kontrolu atlandi: {exc})")

    s("\nBitti.")


if __name__ == "__main__":
    main()
