"""fm_players ile real_world_stats kayıtlarını isim/uyruk bazlı fuzzy
eşleştirmeyle bağlar, sonucu player_map tablosuna yazar.

Gerçek oyuncular FM26'da da gerçek isimleriyle bulunur; regen'ler (gelecekte
üretilen kurgusal oyuncular) hiçbir zaman eşleşmeyecektir — bu beklenen bir
durumdur, sadece gerçek dünya verisi olan oyuncular eşleşir.

Kullanım:
    python etl/match_players.py
    python etl/match_players.py --auto-approve-threshold 95 --min-score 82
"""
from __future__ import annotations

import argparse
import sys
import unicodedata
from pathlib import Path

import pandas as pd
from rapidfuzz import fuzz, process
from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402


def normalize_name(name: str) -> str:
    if not isinstance(name, str):
        return ""
    decomposed = unicodedata.normalize("NFKD", name)
    ascii_only = "".join(c for c in decomposed if not unicodedata.combining(c))
    return " ".join(ascii_only.lower().split())


def name_similarity(a: str, b: str, **_kwargs) -> float:
    """Sadece tam string benzerliği (WRatio) değil; bazı oyuncular Transfermarkt/
    FM'de uzun tam isimle, diğer kaynakta kısa lakap/bilinen isimle geçebilir
    (ör. 'Vinícius José Paixão de Oliveira Júnior' vs 'Vinícius Júnior'). Bu
    yüzden token_set_ratio (fazladan kelimelere toleranslı) ve partial_ratio
    (biri diğerinin alt dizisiyse) ile de karşılaştırıp en iyisini alırız.

    `**_kwargs`: rapidfuzz.process.extractOne, dahili scorer'lara `score_cutoff`
    gibi ek anahtar kelime argümanları geçirir — bu imzayı bozmamak için kabul
    edip yok sayıyoruz."""
    return max(
        fuzz.WRatio(a, b),
        fuzz.token_set_ratio(a, b),
        fuzz.partial_ratio(a, b),
    )


def _load_fm_players(engine: Engine) -> pd.DataFrame:
    df = pd.read_sql(
        "SELECT id, name, nationality, dob, club FROM fm_players", engine
    )
    df["norm_name"] = df["name"].apply(normalize_name)
    return df


def _load_real_world(engine: Engine) -> pd.DataFrame:
    df = pd.read_sql(
        "SELECT id, name, nationality, dob, club FROM real_world_stats", engine
    )
    df["norm_name"] = df["name"].apply(normalize_name)
    return df


def _best_match(query: str, choices: dict[int, str]) -> tuple[int, float] | None:
    if not choices:
        return None
    result = process.extractOne(query, choices, scorer=name_similarity)
    if result is None:
        return None
    _, score, fm_id = result
    return fm_id, score


def build_matches(
    fm_df: pd.DataFrame,
    rw_df: pd.DataFrame,
    min_score: float = 82.0,
    auto_approve_threshold: float = 95.0,
) -> pd.DataFrame:
    # Uyruğa göre grupla: aday havuzunu küçültür, yanlış eşleşme riskini azaltır.
    fm_by_nat: dict[str, dict[int, str]] = {}
    for nat, group in fm_df.groupby(fm_df["nationality"].fillna("__UNKNOWN__")):
        fm_by_nat[nat] = dict(zip(group["id"], group["norm_name"]))
    fm_all = dict(zip(fm_df["id"], fm_df["norm_name"]))

    matches = []
    for _, row in rw_df.iterrows():
        nat = row["nationality"] if pd.notna(row["nationality"]) else "__UNKNOWN__"
        candidates = fm_by_nat.get(nat)
        method = "name+nationality"
        best = _best_match(row["norm_name"], candidates) if candidates else None
        if best is None:
            best = _best_match(row["norm_name"], fm_all)
            method = "name_only"
        if best is None:
            continue
        fm_id, score = best
        if score < min_score:
            continue
        matches.append({
            "fm_player_id": int(fm_id),
            "real_world_stat_id": int(row["id"]),
            "match_confidence": round(float(score), 2),
            "match_method": method,
            "reviewed": 1 if score >= auto_approve_threshold else 0,
        })
    return pd.DataFrame(matches)


def upsert_matches(engine: Engine, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    stmt = text(
        "INSERT INTO player_map "
        "(fm_player_id, real_world_stat_id, match_confidence, match_method, reviewed) "
        "VALUES (:fm_player_id, :real_world_stat_id, :match_confidence, :match_method, :reviewed) "
        "ON DUPLICATE KEY UPDATE match_confidence=VALUES(match_confidence), "
        "match_method=VALUES(match_method), reviewed=VALUES(reviewed)"
    )
    records = df.to_dict(orient="records")
    with engine.begin() as conn:
        conn.execute(stmt, records)
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="fm_players <-> real_world_stats fuzzy eşleştirme")
    parser.add_argument("--min-score", type=float, default=82.0)
    parser.add_argument("--auto-approve-threshold", type=float, default=95.0)
    args = parser.parse_args()

    apply_schema()
    engine = get_engine()
    fm_df = _load_fm_players(engine)
    rw_df = _load_real_world(engine)

    if fm_df.empty or rw_df.empty:
        print("fm_players ya da real_world_stats boş — önce ETL adımlarını çalıştır.")
        return

    matches = build_matches(fm_df, rw_df, args.min_score, args.auto_approve_threshold)
    loaded = upsert_matches(engine, matches)
    auto_approved = int(matches["reviewed"].sum()) if not matches.empty else 0
    print(
        f"{len(rw_df)} gerçek dünya kaydından {loaded} eşleşme bulundu "
        f"({auto_approved} otomatik onaylı, {loaded - auto_approved} manuel incelemeye düştü)."
    )


if __name__ == "__main__":
    main()
