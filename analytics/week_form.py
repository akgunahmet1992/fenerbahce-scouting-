"""WP4.1 — haftalık form snapshot'ı: opponent_adjust form pencerelerini
player_week_form tablosuna upsert eder (PK: player_id + hafta pazartesisi →
aynı hafta ikinci koşu idempotent).
"""
from __future__ import annotations

import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import opponent_adjust, panel  # noqa: E402


def run(engine, quick: bool = False) -> dict:
    from sqlalchemy import text
    fw = opponent_adjust.form_windows(engine)
    if fw is None or len(fw) == 0:
        return {"ok": True, "skipped": True, "not": "form verisi yok (S2/S6 once)"}
    bugun = date.today()
    hafta = bugun - timedelta(days=bugun.weekday())  # pazartesi
    recs = []
    for r in fw.itertuples():
        recs.append({
            "player_id": int(r.player_id), "week_date": hafta,
            "team_id": int(r.team_id) if r.team_id == r.team_id else None,
            "season_id": int(r.season_id) if r.season_id == r.season_id else None,
            "form5": float(r.form5), "form10": float(r.form10),
            "dk5": int(r.dk5), "dk10": int(r.dk10),
            "adj_rating_season": float(r.adj_rating_season)})
    stmt = text(
        "INSERT INTO player_week_form (player_id, week_date, team_id, season_id, "
        "form5, form10, dk5, dk10, adj_rating_season) VALUES (:player_id, :week_date, "
        ":team_id, :season_id, :form5, :form10, :dk5, :dk10, :adj_rating_season) "
        "ON DUPLICATE KEY UPDATE team_id=VALUES(team_id), season_id=VALUES(season_id), "
        "form5=VALUES(form5), form10=VALUES(form10), dk5=VALUES(dk5), "
        "dk10=VALUES(dk10), adj_rating_season=VALUES(adj_rating_season)")
    with engine.begin() as conn:
        for i in range(0, len(recs), 1000):
            conn.execute(stmt, recs[i:i + 1000])
    panel.s(f"  {len(recs)} oyuncu snapshot (hafta {hafta})")
    return {"ok": True, "not": f"{len(recs)} satir upsert (hafta {hafta})"}
