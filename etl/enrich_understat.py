"""Understat xG/xA zenginleştirme — top-5 lig (soccerdata).

FBref Ocak 2026'da Opta lisansını kaybetti; ücretsiz gelişmiş xG için kalan en
temiz kaynak Understat (yalnızca top-5 lig). Bu script soccerdata ile Understat
oyuncu-sezon istatistiğini çeker, `players` tablosundaki oyunculara İSİMLE
eşleştirir (aynı lig içinde) ve `understat_*` kolonlarını günceller.

Ön koşul:  pip install soccerdata   (requirements.txt'te)
Şema:      sql/002_add_advanced_stats.sql (understat_* kolonları) önce çalıştırılmalı.

Kullanım:
    python etl/enrich_understat.py                       # 2025/2026, top-5
    python etl/enrich_understat.py --season 2024/2025
    python etl/enrich_understat.py --min-similarity 85
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from etl.match_players import normalize_name, name_similarity  # noqa: E402

# soccerdata Understat lig adı  ->  Sofascore tournament_name (DB'deki karşılığı)
LEAGUE_MAP = {
    "ENG-Premier League": "Premier League",
    "ESP-La Liga": "LaLiga",
    "ITA-Serie A": "Serie A",
    "GER-Bundesliga": "Bundesliga",
    "FRA-Ligue 1": "Ligue 1",
}

# Understat kolonu -> DB kolonu
US_COLS = {
    "xg": "understat_xg", "np_xg": "understat_npxg", "xa": "understat_xa",
    "xg_chain": "understat_xg_chain", "xg_buildup": "understat_xg_buildup",
    "shots": "understat_shots", "key_passes": "understat_key_passes",
}


def safe_print(text_: str) -> None:
    print(str(text_).encode("ascii", "replace").decode())


def load_db_players(engine) -> pd.DataFrame:
    """DB oyuncuları: eşleştirme için isim + lig + id (oyuncu başına tek satır)."""
    df = pd.read_sql(
        "SELECT sofascore_id, name, tournament_name FROM players "
        "WHERE minutes_played >= 300", engine)
    df = df.drop_duplicates("sofascore_id")
    df["norm"] = df["name"].map(normalize_name)
    return df


def best_match(us_name: str, candidates: pd.DataFrame, min_sim: float):
    """candidates (aynı lig) içinde en iyi isim eşleşmesi -> (sofascore_id, sim)."""
    if candidates.empty:
        return None, 0.0
    norm = normalize_name(us_name)
    # Hızlı ön eleme: aynı ilk harf ya da token kesişimi olanlar yeter, ama
    # havuz küçük (lig başına ~500) → doğrudan en iyi benzerliği al.
    best_id, best_sim = None, 0.0
    for sid, cand in zip(candidates["sofascore_id"], candidates["norm"]):
        sim = name_similarity(norm, cand)
        if sim > best_sim:
            best_id, best_sim = sid, sim
    if best_sim >= min_sim:
        return int(best_id), best_sim
    return None, best_sim


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--season", default="2025/2026", help="Understat sezonu (YYYY/YYYY)")
    ap.add_argument("--min-similarity", type=float, default=82.0)
    ap.add_argument("--cache-dir", default=None, help="soccerdata veri dizini (ops.)")
    args = ap.parse_args()

    try:
        import soccerdata as sd
    except ImportError:
        safe_print("HATA: soccerdata kurulu degil. `pip install soccerdata`")
        sys.exit(1)

    engine = get_engine()
    db = load_db_players(engine)
    safe_print(f"DB'de eslestirilebilir {len(db)} oyuncu (>=300 dk).")

    update_sql = text(
        "UPDATE players SET " + ", ".join(f"{c}=:{c}" for c in US_COLS.values())
        + ", understat_matched=1 WHERE sofascore_id=:sid")

    total_matched = 0
    for us_league, tname in LEAGUE_MAP.items():
        cands = db[db["tournament_name"] == tname]
        safe_print(f"\n=== {us_league} -> '{tname}' ({len(cands)} DB adayi) ===")
        if cands.empty:
            safe_print("  DB'de bu lig yok (once o ligi Sofascore'dan cek). Atlaniyor.")
            continue
        try:
            us_kwargs = {"leagues": us_league, "seasons": args.season}
            if args.cache_dir:  # None geçilince soccerdata mkdir(None) hatası veriyor
                us_kwargs["data_dir"] = args.cache_dir
            us = sd.Understat(**us_kwargs)
            stats = us.read_player_season_stats()
        except Exception as exc:  # noqa: BLE001
            safe_print(f"  Understat cekilemedi ({us_league}): {exc}")
            continue
        stats = stats.reset_index()
        safe_print(f"  Understat'ta {len(stats)} oyuncu-sezon.")

        payload, matched = [], 0
        for _, r in stats.iterrows():
            sid, sim = best_match(str(r.get("player", r.get("player_id", ""))),
                                  cands, args.min_similarity)
            if sid is None:
                continue
            row = {"sid": sid}
            for us_c, db_c in US_COLS.items():
                val = r.get(us_c)
                row[db_c] = None if pd.isna(val) else float(val)
            payload.append(row)
            matched += 1
        if payload:
            with engine.begin() as conn:
                conn.execute(update_sql, payload)
        total_matched += matched
        safe_print(f"  -> {matched} oyuncu eslesti ve guncellendi.")

    safe_print(f"\nBitti. Toplam {total_matched} oyuncuya Understat xG yazildi.")
    safe_print("Kontrol: SELECT name, understat_npxg, understat_xg_chain FROM players "
               "WHERE understat_matched=1 ORDER BY understat_npxg DESC LIMIT 10;")


if __name__ == "__main__":
    main()
