"""Sofascore MAÇ-verisi scraper'ı (WP1.3) — DB v2 yıldız şemasını doldurur.

Akış: sezon seç → event listesi (sayfalı) → `matches`'e upsert → bitmiş ve
işlenmemiş maçlar için lineups / statistics / incidents → player_matches,
team_matches, incidents + dim tabloları. Üç kaynak AYRI checkpoint kolonuyla
işaretlenir (matches.lineups_fetched_at / stats_fetched_at /
incidents_fetched_at) → kesilen koşu kaldığı yerden sürer; ikinci koşu
tamamlanmış maç için 0 ağ isteği yapar ("0 yeni satır" kabul kriteri).

Kullanım:
    python etl/match_scraper.py --league 52                  # Süper Lig, güncel sezon
    python etl/match_scraper.py --league 52 --season-back 1  # bir önceki sezon
    python etl/match_scraper.py --league 52 --limit 3        # mini test
    python etl/match_scraper.py --league 52 --since 8        # haftalık delta

=== OPUS/SONNET NOTU ===
- Alan adları WP1.2 canlı probe'undan (etl/probe_match_output.md). "ADAY"
  yorumu taşıyan anahtarlar probe'da görülmedi; yanlışlarsa koşu sonunda
  oturum_ciktilari/alan_raporu.json -> "haritada_var_ama_hic_gorulmedi"
  bölümünde görünür. Düzeltme: SADECE ilgili PM_STAT_MAP / TM_KEY_MAP
  girdisini alan_raporu.json'daki gerçek adla değiştir; değer ASLA türetme.
- Cloudflare/Playwright altyapısı etl/sofascore_scraper.py'den import edilir,
  ORAYA DOKUNMA.
- 404 = kalıcı (checkpoint işaretle, geç, retry yok); 429/5xx/ağ = geçici
  (işaretleME, sonraki koşu dener). Bu üçlü-statü davranışını değiştirme.
- Konsol print'leri ASCII-güvenli kalmalı (s() helper).
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402
from etl.sofascore_scraper import (  # noqa: E402
    _FETCH_JS, _dob_from_ts, _launch, fetch_json, list_seasons, refresh_clearance,
)

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "oturum_ciktilari"

# ---------------------------------------------------------------- alan haritaları

# lineups.players[].statistics -> player_matches kolonları.
# DİKKAT: maç endpoint'i TEKİL adlar kullanır (totalPass), sezon endpoint'i
# ÇOĞUL (totalPasses) — sofascore_scraper.STAT_FIELDS ile KARIŞTIRMA.
PM_STAT_MAP = {
    "minutesPlayed": "minutes_played",            # probe'da doğrulandı
    "rating": "rating",                           # doğrulandı
    "goals": "goals",                             # ADAY
    "goalAssist": "assists",                      # doğrulandı
    "expectedGoals": "expected_goals",            # CLAUDE.md: varsa al, yoksa NULL
    "expectedAssists": "expected_assists",        # doğrulandı
    "totalShots": "total_shots",                  # doğrulandı (probe maçında görüldü)
    "onTargetScoringAttempt": "shots_on_target",  # ADAY
    "keyPass": "key_passes",                      # ADAY
    "totalPass": "total_passes",                  # doğrulandı (TEKİL!)
    "accuratePass": "accurate_passes",            # doğrulandı
    "totalTackle": "tackles",                     # ADAY
    "interceptionWon": "interceptions",           # ADAY
    "duelWon": "duels_won",                       # doğrulandı
    "touches": "touches",                         # doğrulandı
    # --- v2.1 rol-analizi kolonları (alan_raporu.json envanterinde doğrulandı,
    # 2026-07-18; sql/013 ile eklendi — tarihsel maçlar NULL, delta doldurur) ---
    "accurateLongBalls": "accurate_long_balls",   # doğrulandı (n=31596)
    "totalClearance": "clearances",               # doğrulandı (n=30609)
    "aerialWon": "aerial_won",                    # doğrulandı (n=25865)
    "ballRecovery": "ball_recovery",              # doğrulandı (n=48031)
    "totalCross": "total_crosses",                # doğrulandı (n=24179)
    "wonContest": "dribbles_won",                 # doğrulandı (n=18361)
    # --- v2.3 hız/kondisyon (sql/014; envanterde doğrulandı, n=31907) ---
    "topSpeed": "top_speed",
    "kilometersCovered": "km_covered",
    "numberOfSprints": "sprint_sayisi",
}

# /statistics (takım seviyesi, period="ALL") key -> team_matches kolonu.
# Yalnız ballPossession probe'da doğrulandı; kalanlar ADAY (bkz. modül notu).
TM_KEY_MAP = {
    "ballPossession": "possession_pct",   # doğrulandı
    "totalShotsOnGoal": "total_shots",    # ADAY
    "shotsOnGoal": "shots_on_target",     # ADAY
    "cornerKicks": "corners",             # ADAY
    "fouls": "fouls",                     # ADAY
    "yellowCards": "yellow_cards",        # ADAY
    "redCards": "red_cards",              # ADAY
    "passes": "total_passes",             # ADAY
    "accuratePasses": "accurate_passes",  # ADAY
    "bigChanceCreated": "big_chances",    # ADAY
    "offsides": "offsides",               # ADAY
}

# (incidentType, incidentClass) -> bizim normalize tip.
INC_TYPE_MAP = {
    ("goal", "penalty"): "penalty",
    ("goal", "ownGoal"): "own_goal",
    ("card", "yellow"): "yellow_card",
    ("card", "red"): "red_card",
    ("card", "yellowRed"): "yellow_red",   # 2. sarıdan kırmızı (hem sarı hem kırmızı sayılır)
}
INC_FALLBACK = {"goal": "goal", "card": "yellow_card",
                "substitution": "substitution", "varDecision": "var_decision"}

MATCH_COLS = ["match_id", "tournament_id", "season_id", "season_label", "round_num",
              "match_date", "home_team_id", "away_team_id", "home_score", "away_score",
              "status"]
PM_BASE_COLS = ["match_id", "player_id", "team_id", "position", "is_starter"]
PM_STAT_COLS = list(dict.fromkeys(PM_STAT_MAP.values()))
PM_COLS = PM_BASE_COLS + PM_STAT_COLS + ["yellow_cards", "red_cards"]
TM_COLS = ["match_id", "team_id", "is_home", "possession_pct", "total_shots",
           "shots_on_target", "corners", "fouls", "yellow_cards", "red_cards",
           "total_passes", "accurate_passes", "accurate_passes_pct", "big_chances",
           "offsides"]
INC_COLS = ["match_id", "minute", "added_time", "incident_type", "team_id",
            "player_id", "related_player_id", "rescinded"]


def s(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------- fetch (3'lü statü)

def fetch_json_status(page, path: str, delay: float, retries: int = 4):
    """("ok", data) | ("nodata", None) 404'te (KALICI) | ("error", msg) diğerinde.
    enrich_attributes.py'nin deseni — burada BİR KEZ tanımlı (çift tanım yasak)."""
    last = None
    for attempt in range(retries):
        res = page.evaluate(_FETCH_JS, path)
        status = res["status"]
        if status == 200:
            page.wait_for_timeout(int(delay * 1000))
            return "ok", json.loads(res["body"])
        if status == 404:
            page.wait_for_timeout(int(delay * 1000))
            return "nodata", None
        last = f"{status}: {res['body'][:120]}"
        page.wait_for_timeout(int((delay + attempt) * 1000))
    return "error", last


# ---------------------------------------------------------------- alan envanteri

class Envanter:
    """Koşuda görülen TÜM istatistik anahtarları. alan_raporu.json'a yazılır —
    'ADAY' haritaların doğrulanması / düzeltilmesi bu dosyadan yapılır."""

    def __init__(self) -> None:
        self.team_keys: dict = {}
        self.player_keys: dict = {}

    def gor_team(self, key, name) -> None:
        if not key:
            return
        e = self.team_keys.setdefault(key, {"gorunen_ad": name, "n": 0,
                                            "kolon": TM_KEY_MAP.get(key)})
        e["n"] += 1

    def gor_player(self, key) -> None:
        e = self.player_keys.setdefault(key, {"n": 0, "kolon": PM_STAT_MAP.get(key)})
        e["n"] += 1

    def rapor(self) -> dict:
        return {
            "zaman": datetime.now().isoformat(timespec="seconds"),
            "aciklama": ("kolon=null olan anahtarlar haritada yok (bilgi); "
                         "'haritada_var_ama_hic_gorulmedi' icindeki ADAY'lar "
                         "muhtemelen yanlis adlandirilmis -> PM_STAT_MAP/TM_KEY_MAP duzelt"),
            "takim_anahtarlari": self.team_keys,
            "oyuncu_anahtarlari": self.player_keys,
            "haritada_var_ama_hic_gorulmedi": {
                "takim": [k for k in TM_KEY_MAP if k not in self.team_keys],
                "oyuncu": [k for k in PM_STAT_MAP if k not in self.player_keys],
            },
        }

    def yaz(self) -> Path:
        OUT_DIR.mkdir(exist_ok=True)
        p = OUT_DIR / "alan_raporu.json"
        p.write_text(json.dumps(self.rapor(), indent=2, ensure_ascii=False),
                     encoding="utf-8")
        return p


# ---------------------------------------------------------------- parse yardımcıları

def _num(v):
    """Skor int ya da {'current': n} dict gelebilir — ikisini de karşıla."""
    if isinstance(v, dict):
        v = v.get("current")
    return v if isinstance(v, (int, float)) else None


def _round_no(ri):
    return ri.get("round") if isinstance(ri, dict) else None


def _ts_to_dt(ts):
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).replace(tzinfo=None)


def event_to_row(e: dict, tid: int, sid: int, slabel: str) -> dict:
    return {
        "match_id": e["id"],
        "tournament_id": tid,
        "season_id": sid,
        "season_label": slabel,
        "round_num": _round_no(e.get("roundInfo")),
        "match_date": _ts_to_dt(e.get("startTimestamp")),
        "home_team_id": (e.get("homeTeam") or {}).get("id"),
        "away_team_id": (e.get("awayTeam") or {}).get("id"),
        "home_score": _num(e.get("homeScore")),
        "away_score": _num(e.get("awayScore")),
        "status": (e.get("status") or {}).get("type"),
    }


def _dim_row(p: dict) -> dict:
    return {"player_id": p.get("id"), "name": p.get("name"),
            "date_of_birth": _dob_from_ts(p.get("dateOfBirthTimestamp")),
            "position": p.get("position"), "height_cm": p.get("height"),
            "country": (p.get("country") or {}).get("name")}


# ---------------------------------------------------------------- upsert'ler

def _upsert(engine, table: str, cols: list[str], key_cols: set[str], rows: list[dict],
            skip_update: set[str] = frozenset()) -> int:
    """Genel INSERT ... ON DUPLICATE KEY UPDATE (upsert_players deseni)."""
    if not rows:
        return 0
    ph = ", ".join(f":{c}" for c in cols)
    upd_cols = [c for c in cols if c not in key_cols and c not in skip_update]
    upd = ", ".join(f"{c}=VALUES({c})" for c in upd_cols) or f"{cols[0]}={cols[0]}"
    stmt = text(f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({ph}) "
                f"ON DUPLICATE KEY UPDATE {upd}")
    norm = [{c: r.get(c) for c in cols} for r in rows]
    with engine.begin() as conn:
        conn.execute(stmt, norm)
    return len(norm)


def upsert_matches(engine, rows):
    # checkpoint kolonlarına (lineups/stats/incidents_fetched_at) DOKUNULMAZ.
    return _upsert(engine, "matches", MATCH_COLS, {"match_id"}, rows)


def upsert_player_matches(engine, rows):
    # kart kolonları incidents'tan türetilir; upsert onları güncellemeSİN.
    return _upsert(engine, "player_matches", PM_COLS, {"match_id", "player_id"}, rows,
                   skip_update={"yellow_cards", "red_cards"})


def upsert_team_matches(engine, rows):
    return _upsert(engine, "team_matches", TM_COLS, {"match_id", "team_id"}, rows)


def upsert_players_dim(engine, rows):
    cols = ["player_id", "name", "date_of_birth", "position", "height_cm", "country"]
    rows = [r for r in rows if r.get("player_id") is not None]
    dedup = {r["player_id"]: r for r in rows}
    return _upsert(engine, "players_dim", cols, {"player_id"}, list(dedup.values()))


def upsert_teams_dim(engine, teams: dict, tid: int):
    rows = [{"team_id": k, "name": v, "tournament_id": tid} for k, v in teams.items()]
    return _upsert(engine, "teams_dim", ["team_id", "name", "tournament_id"],
                   {"team_id"}, rows)


def upsert_league_dim(engine, tid: int, name, country):
    return _upsert(engine, "leagues_dim", ["tournament_id", "name", "country"],
                   {"tournament_id"},
                   [{"tournament_id": tid, "name": name, "country": country}])


def _mark(engine, match_id: int, col: str, when: datetime) -> None:
    with engine.begin() as conn:
        conn.execute(text(f"UPDATE matches SET {col}=:t WHERE match_id=:m"),
                     {"t": when, "m": match_id})


# ---------------------------------------------------------------- sezon + event listesi

def pick_season(page, tid: int, delay: float, season_back: int):
    """En yeni DOLU (eventli) sezondan season_back geriye. Başlamamış sezon
    (26/27 gibi) events endpoint'inde 404/boş döner → geçilir (S1 dersi).
    Döner: (season_id, label, ilk_sayfa_eventleri) ya da (None, None, [])."""
    candidates = list_seasons(page, tid, delay)
    filled_seen = 0
    for sid, label in candidates[:4 + season_back * 2]:
        status, data = fetch_json_status(
            page, f"/api/v1/unique-tournament/{tid}/season/{sid}/events/last/0",
            delay, retries=2)
        events0 = (data or {}).get("events") or [] if status == "ok" else []
        if not events0:
            s(f"    sezon {label} (id={sid}) bos/baslamamis - geciliyor")
            continue
        if filled_seen == season_back:
            return sid, label, events0
        s(f"    sezon {label} (id={sid}) dolu ama atlaniyor (--season-back {season_back})")
        filled_seen += 1
    return None, None, []


def collect_events(page, tid: int, sid: int, delay: float, since_days,
                   first_page: list, max_pages: int = 60) -> list[dict]:
    """events/last/{n} sayfalarını toplar. Durma: boş sayfa / 404 / hata
    (sayfalama sonu sinyali probe'da görülmedi → ikisi de son kabul edilir).
    --since: bir sayfanın TÜM eventleri eşikten eskiyse erken dur
    (varsayım: 'last' en-yeni-önce sıralı; yanlışsa sadece optimizasyon kaybı,
    doğruluk checkpoint'lerle korunur)."""
    events = list(first_page)
    cutoff = None
    if since_days:
        cutoff = datetime.now(timezone.utc).timestamp() - since_days * 86400

    def page_all_old(evs):
        return cutoff is not None and evs and all(
            (e.get("startTimestamp") or 0) < cutoff for e in evs)

    if page_all_old(first_page):
        return events
    for page_no in range(1, max_pages):
        status, data = fetch_json_status(
            page, f"/api/v1/unique-tournament/{tid}/season/{sid}/events/last/{page_no}",
            delay, retries=2)
        if status != "ok":
            if status == "error":
                s(f"    ! event sayfa {page_no} gecici hata ({data}) - "
                  f"kalan sayfalar sonraki kosuda")
            break
        evs = data.get("events") or []
        if not evs:
            break
        events.extend(evs)
        if page_all_old(evs):
            break
    return events


def select_todo(engine, tid: int, sid: int, since_days, limit) -> list[dict]:
    """Detayı eksik BİTMİŞ maçlar (DB'den — yarım kalan koşu da böyle sürer)."""
    where = ["tournament_id=:tid", "season_id=:sid", "status='finished'",
             "(lineups_fetched_at IS NULL OR stats_fetched_at IS NULL "
             "OR incidents_fetched_at IS NULL)"]
    params: dict = {"tid": tid, "sid": sid}
    if since_days:
        where.append("match_date >= :cut")
        params["cut"] = _now() - timedelta(days=since_days)
    sql = ("SELECT match_id, home_team_id, away_team_id, lineups_fetched_at, "
           "stats_fetched_at, incidents_fetched_at FROM matches "
           f"WHERE {' AND '.join(where)} ORDER BY match_date")
    if limit:
        sql += " LIMIT :lim"
        params["lim"] = int(limit)
    with engine.connect() as conn:
        return [dict(r._mapping) for r in conn.execute(text(sql), params)]


# ---------------------------------------------------------------- maç detay işleme

def process_lineups(engine, page, m: dict, delay: float, env: Envanter):
    status, data = fetch_json_status(page, f"/api/v1/event/{m['match_id']}/lineups", delay)
    if status == "error":
        return "error", data
    when = _now()
    if status == "nodata":  # kalıcı: bu maç için lineup yok — işaretle, geç
        _mark(engine, m["match_id"], "lineups_fetched_at", when)
        return "nodata", 0
    pm_rows, dim_rows = [], []
    for side, team_key in (("home", "home_team_id"), ("away", "away_team_id")):
        for entry in (data.get(side) or {}).get("players") or []:
            p = entry.get("player") or {}
            pid = p.get("id")
            if pid is None:
                continue
            dim_rows.append(_dim_row(p))
            stats = entry.get("statistics") or {}
            for k in stats:
                env.gor_player(k)
            # KURAL (tek yerde): oynamayan yedek (statistics boş ya da
            # minutesPlayed yok/0) player_matches'e YAZILMAZ.
            if not stats or not stats.get("minutesPlayed"):
                continue
            row = {"match_id": m["match_id"], "player_id": pid,
                   "team_id": entry.get("teamId") or m.get(team_key),
                   "position": entry.get("position"),
                   "is_starter": 0 if entry.get("substitute") else 1,
                   "yellow_cards": None, "red_cards": None}
            for jkey, col in PM_STAT_MAP.items():
                row[col] = stats.get(jkey)
            pm_rows.append(row)
    upsert_player_matches(engine, pm_rows)
    upsert_players_dim(engine, dim_rows)
    _mark(engine, m["match_id"], "lineups_fetched_at", when)
    return "ok", len(pm_rows)


def process_statistics(engine, page, m: dict, delay: float, env: Envanter):
    status, data = fetch_json_status(page, f"/api/v1/event/{m['match_id']}/statistics", delay)
    if status == "error":
        return "error", data
    when = _now()
    if status == "nodata":
        _mark(engine, m["match_id"], "stats_fetched_at", when)
        return "nodata", 0
    all_block = next((b for b in data.get("statistics") or []
                      if b.get("period") == "ALL"), None)
    rows = []
    home = {"match_id": m["match_id"], "team_id": m.get("home_team_id"), "is_home": 1}
    away = {"match_id": m["match_id"], "team_id": m.get("away_team_id"), "is_home": 0}
    if all_block:
        for grp in all_block.get("groups") or []:
            for item in grp.get("statisticsItems") or []:
                key = item.get("key")
                env.gor_team(key, item.get("name"))
                col = TM_KEY_MAP.get(key)
                if col:  # haritada olmayan key'e TAHMİNLE yazılmaz (envanterde görünür)
                    home[col] = item.get("homeValue")
                    away[col] = item.get("awayValue")
    for r in (home, away):
        if r["team_id"] is None:
            continue
        # aritmetik türetme (uydurma değil): iki bileşen de geldiyse yüzde hesapla
        if r.get("accurate_passes") is not None and r.get("total_passes"):
            r["accurate_passes_pct"] = round(r["accurate_passes"] / r["total_passes"] * 100, 2)
        rows.append(r)
    upsert_team_matches(engine, rows)
    _mark(engine, m["match_id"], "stats_fetched_at", when)
    return "ok", len(rows)


def process_incidents(engine, page, m: dict, delay: float):
    status, data = fetch_json_status(page, f"/api/v1/event/{m['match_id']}/incidents", delay)
    if status == "error":
        return "error", data
    when = _now()
    if status == "nodata":
        _mark(engine, m["match_id"], "incidents_fetched_at", when)
        return "nodata", 0
    rows = []
    for inc in (data or {}).get("incidents") or []:
        itype = inc.get("incidentType")
        if itype in ("period", "injuryTime", None):
            continue
        our = INC_TYPE_MAP.get((itype, inc.get("incidentClass"))) or INC_FALLBACK.get(itype)
        if our is None:
            continue
        is_home = inc.get("isHome")
        # team_id: golde SKOR TABELASINDA sayılan taraf (own_goal'da golcü rakip
        # takımdandır — RAPM bu koda göre yazıldı, değiştirme); kart/değişiklikte
        # oyuncunun tarafı.
        if is_home is True:
            team_id = m.get("home_team_id")
        elif is_home is False:
            team_id = m.get("away_team_id")
        else:
            team_id = None
        if itype == "substitution":
            pid = (inc.get("playerIn") or {}).get("id")
            rel = (inc.get("playerOut") or {}).get("id")
        else:
            pid = (inc.get("player") or {}).get("id")
            rel = (inc.get("assist1") or {}).get("id")
        at = inc.get("addedTime")
        if at == 999:  # period sentineli başka tipte sızarsa
            at = None
        rows.append({"match_id": m["match_id"], "minute": inc.get("time"),
                     "added_time": at, "incident_type": our, "team_id": team_id,
                     "player_id": pid, "related_player_id": rel,
                     "rescinded": (1 if inc.get("rescinded") else 0)
                     if itype == "card" else None})
    # idempotency: doğal unique key yok → sil + yaz + işaretle TEK transaction'da.
    ph = ", ".join(f":{c}" for c in INC_COLS)
    ins = text(f"INSERT INTO incidents ({', '.join(INC_COLS)}) VALUES ({ph})")
    norm = [{c: r.get(c) for c in INC_COLS} for r in rows]
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM incidents WHERE match_id=:m"), {"m": m["match_id"]})
        if norm:
            conn.execute(ins, norm)
        conn.execute(text("UPDATE matches SET incidents_fetched_at=:t WHERE match_id=:m"),
                     {"t": when, "m": m["match_id"]})
    return "ok", len(rows)


def derive_cards(engine, match_id: int) -> None:
    """Kartları incidents'tan türetir (rescinded hariç; yellow_red hem sarı hem
    kırmızı sayılır). team_matches'ta endpoint değeri varsa korunur (COALESCE)."""
    pm_sql = text("""
        UPDATE player_matches pm
        JOIN (SELECT player_id,
                     SUM(incident_type IN ('yellow_card','yellow_red')) yc,
                     SUM(incident_type IN ('red_card','yellow_red')) rc
              FROM incidents
              WHERE match_id=:m AND player_id IS NOT NULL
                AND (rescinded IS NULL OR rescinded=0)
              GROUP BY player_id) i ON i.player_id = pm.player_id
        SET pm.yellow_cards=i.yc, pm.red_cards=i.rc
        WHERE pm.match_id=:m""")
    tm_sql = text("""
        UPDATE team_matches tm
        JOIN (SELECT team_id,
                     SUM(incident_type IN ('yellow_card','yellow_red')) yc,
                     SUM(incident_type IN ('red_card','yellow_red')) rc
              FROM incidents
              WHERE match_id=:m AND team_id IS NOT NULL
                AND (rescinded IS NULL OR rescinded=0)
              GROUP BY team_id) i ON i.team_id = tm.team_id
        SET tm.yellow_cards=COALESCE(tm.yellow_cards, i.yc),
            tm.red_cards=COALESCE(tm.red_cards, i.rc)
        WHERE tm.match_id=:m""")
    with engine.begin() as conn:
        conn.execute(pm_sql, {"m": match_id})
        conn.execute(tm_sql, {"m": match_id})


# ---------------------------------------------------------------- lig koşusu

def run_league(page, engine, tid: int, season_back: int, since_days, limit,
               delay: float, env: Envanter) -> dict:
    """Bir lig + TEK sezon çekimi (tek_komut.py de bunu çağırır)."""
    sid, slabel, first_events = pick_season(page, tid, delay, season_back)
    if sid is None:
        s(f"  !! lig {tid}: dolu sezon yok (season_back={season_back})")
        return {"tid": tid, "season_back": season_back, "ok": False, "hata": 0,
                "events": 0, "islenen": 0, "not": "dolu sezon yok"}
    s(f"  lig {tid} sezon {slabel} (id={sid})")

    events = collect_events(page, tid, sid, delay, since_days, first_events)
    upsert_matches(engine, [event_to_row(e, tid, sid, slabel) for e in events])

    teams: dict = {}
    lname = lcountry = None
    for e in events:
        for side in ("homeTeam", "awayTeam"):
            t = e.get(side) or {}
            if t.get("id"):
                teams[t["id"]] = t.get("name")
        if lname is None:
            tour = e.get("tournament") or {}
            lname = tour.get("name")
            lcountry = ((tour.get("category") or {}).get("name"))
    upsert_teams_dim(engine, teams, tid)
    if lname:
        upsert_league_dim(engine, tid, lname, lcountry)

    todo = select_todo(engine, tid, sid, since_days, limit)
    s(f"    {len(events)} event listelendi; {len(todo)} mac detay bekliyor")
    failures = 0
    for i, m in enumerate(todo, 1):
        if i > 1 and i % 40 == 1:
            refresh_clearance(page)  # uzun koşuda oturumu taze tut
        try:
            if m["lineups_fetched_at"] is None:
                st, info = process_lineups(engine, page, m, delay, env)
                if st == "error":
                    failures += 1
                    s(f"    ! mac {m['match_id']} lineups gecici hata: {info}")
            if m["stats_fetched_at"] is None:
                st, info = process_statistics(engine, page, m, delay, env)
                if st == "error":
                    failures += 1
                    s(f"    ! mac {m['match_id']} statistics gecici hata: {info}")
            if m["incidents_fetched_at"] is None:
                st, info = process_incidents(engine, page, m, delay)
                if st == "error":
                    failures += 1
                    s(f"    ! mac {m['match_id']} incidents gecici hata: {info}")
            derive_cards(engine, m["match_id"])
        except Exception as exc:  # noqa: BLE001 — bir maç diğerlerini durdurmasın
            failures += 1
            s(f"    !! mac {m['match_id']} istisna: {exc}")
        if i % 20 == 0:
            s(f"    ...{i}/{len(todo)} (hata={failures})")
    return {"tid": tid, "sid": sid, "label": slabel, "season_back": season_back,
            "events": len(events), "islenen": len(todo), "hata": failures,
            "ok": failures == 0}


# ---------------------------------------------------------------- CLI

def main() -> None:
    ap = argparse.ArgumentParser(description="Sofascore mac-verisi -> DB v2 yildiz sema")
    ap.add_argument("--league", type=int, default=52,
                    help="tournament id (varsayilan 52 = Super Lig)")
    ap.add_argument("--season-back", type=int, default=0,
                    help="en yeni dolu sezondan N geriye (0=guncel)")
    ap.add_argument("--since", type=int,
                    help="yalniz son N gunun maclari (haftalik delta)")
    ap.add_argument("--limit", type=int, help="en fazla N mac detayi isle (test)")
    ap.add_argument("--delay", type=float, default=2.0)
    ap.add_argument("--headful", action="store_true")
    args = ap.parse_args()

    apply_schema()
    engine = get_engine()
    env = Envanter()
    with sync_playwright() as pw:
        browser, page = _launch(pw, args.headful)
        try:
            res = run_league(page, engine, args.league, args.season_back,
                             args.since, args.limit, args.delay, env)
        finally:
            browser.close()
    p = env.yaz()
    s(f"\nAlan envanteri: {p}")
    s(f"Ozet: {res}")
    if res.get("hata"):
        s("GECICI hatalar var - AYNI komutu tekrar calistir, kaldigi yerden tamamlar.")


if __name__ == "__main__":
    main()
