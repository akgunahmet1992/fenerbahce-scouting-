"""Sofascore oyuncu + sezon istatistiği scraper'ı (Playwright / gerçek Chromium).

Her lig-sezon için oyuncuları TEK `players` tablosuna yazar: kimlik (kadro
endpoint'inden) + performans statları (lig-sezon statistics endpoint'inden)
oyuncu id'sinde birleştirilir, satır başına bir oyuncu-lig-sezon olur.

Sofascore düz Python isteklerini Cloudflare ile 403'ler; bu yüzden gerçek bir
tarayıcı (Playwright headless Chromium) açıp JSON'u SAYFA JS CONTEXT'inden
fetch ederiz — Cloudflare doğal olarak geçilir.

Ön koşul (bir kez):
    pip install playwright
    python -m playwright install chromium

Kullanım:
    python etl/sofascore_scraper.py                        # config'teki tüm ligler, en güncel sezon
    python etl/sofascore_scraper.py --leagues 52,17,8      # sadece bu ligler
    python etl/sofascore_scraper.py --season 77805         # belirli sezon id
    python etl/sofascore_scraper.py --headful              # görünür tarayıcı (debug)
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import yaml
from playwright.sync_api import sync_playwright
from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
CLEARANCE_URL = "https://www.sofascore.com/football"

# JSON (camelCase) -> DB kolonu (snake_case). statistics endpoint'ine bu
# alanların hepsi `fields` parametresiyle istenir; dönmeyen alanlar None kalır.
STAT_FIELDS = {
    "rating": "rating", "goals": "goals", "assists": "assists",
    "expectedGoals": "expected_goals", "expectedAssists": "expected_assists",
    "minutesPlayed": "minutes_played", "appearances": "appearances",
    "matchesStarted": "matches_started", "totalShots": "total_shots",
    "shotsOnTarget": "shots_on_target", "bigChancesCreated": "big_chances_created",
    "bigChancesMissed": "big_chances_missed", "keyPasses": "key_passes",
    "accuratePasses": "accurate_passes", "accuratePassesPercentage": "accurate_passes_pct",
    "totalPasses": "total_passes", "successfulDribbles": "successful_dribbles",
    "successfulDribblesPercentage": "successful_dribbles_pct", "tackles": "tackles",
    "interceptions": "interceptions", "clearances": "clearances",
    "blockedShots": "blocked_shots", "dribbledPast": "dribbled_past",
    "wasFouled": "was_fouled", "yellowCards": "yellow_cards", "redCards": "red_cards",
    "penaltyGoals": "penalty_goals", "penaltiesTaken": "penalties_taken",
    "goalsAssistsSum": "goals_assists_sum", "saves": "saves",
    "goalsConceded": "goals_conceded", "cleanSheet": "clean_sheet",
    "goalsPrevented": "goals_prevented", "savedShotsFromInsideTheBox": "saved_shots_inside_box",
    "aerialDuelsWon": "aerial_duels_won", "aerialDuelsWonPercentage": "aerial_duels_won_pct",
    "possessionLost": "possession_lost", "touches": "touches",
    # --- Gelişmiş alanlar (sql/002_add_advanced_stats.sql ile eklenen kolonlar).
    # Sofascore bu alanı döndürmezse `fields=` sonuçta olmaz → kolon NULL kalır.
    # Pas / oyun kurulumu
    "accurateLongBalls": "accurate_long_balls",
    "accurateLongBallsPercentage": "accurate_long_balls_pct",
    "totalCross": "total_crosses", "accurateCrosses": "accurate_crosses",
    "accurateCrossesPercentage": "accurate_crosses_pct",
    "accurateOwnHalfPasses": "passes_own_half",
    "accurateOppositionHalfPasses": "passes_opp_half",
    "passToAssist": "pass_to_assist",
    # İkili mücadele
    "totalDuelsWon": "total_duels_won",
    "totalDuelsWonPercentage": "total_duels_won_pct",
    "groundDuelsWon": "ground_duels_won",
    "groundDuelsWonPercentage": "ground_duels_won_pct",
    # Savunma / güvenlik
    "ballRecovery": "ball_recovery",
    "possessionWonAttThird": "possession_won_att_third",
    "dispossessed": "dispossessed", "fouls": "fouls", "offsides": "offsides",
    "errorLeadToShot": "error_lead_to_shot", "errorLeadToGoal": "error_lead_to_goal",
    "penaltyWon": "penalty_won", "penaltyConceded": "penalty_conceded",
    # Şut detayı
    "shotsFromInsideTheBox": "shots_inside_box",
    "goalsFromInsideTheBox": "goals_inside_box",
    "headedGoals": "headed_goals", "hitWoodwork": "hit_woodwork",
    # Kaleci detayı
    "highClaims": "high_claims", "punches": "punches",
    "penaltySave": "penalties_saved", "runsOut": "runs_out",
    "goalKicks": "accurate_goal_kicks",
}
STAT_COLUMNS = list(STAT_FIELDS.values())

# players tablosunun tam kolon listesi (upsert için).
IDENTITY_COLUMNS = [
    "sofascore_id", "name", "slug", "short_name", "position", "detailed_positions",
    "date_of_birth", "age", "height_cm", "preferred_foot", "country",
    "jersey_number", "market_value_eur", "profile_url",
    "team_id", "team_name", "tournament_id", "tournament_name",
    "season_id", "season_label",
]
ALL_COLUMNS = IDENTITY_COLUMNS + STAT_COLUMNS

_FETCH_JS = """
async (path) => {
    const r = await fetch('https://www.sofascore.com' + path, {
        headers: { 'Accept': 'application/json' }, credentials: 'include' });
    return { status: r.status, body: await r.text() };
}
"""


def _launch(pw, headful: bool):
    browser = pw.chromium.launch(headless=not headful)
    ctx = browser.new_context(user_agent=USER_AGENT, locale="en-US")
    page = ctx.new_page()
    refresh_clearance(page)
    return browser, page


def refresh_clearance(page) -> None:
    """Cloudflare clearance için ana siteye gider. Uzun (çok-lig) koşularda her
    ligin başında tekrar çağrılır ki oturum bayatlamasın."""
    page.goto(CLEARANCE_URL, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(4000)


def fetch_json(page, path: str, delay: float, retries: int = 4) -> dict:
    last = None
    for attempt in range(retries):
        res = page.evaluate(_FETCH_JS, path)
        if res["status"] == 200:
            page.wait_for_timeout(int(delay * 1000))
            return json.loads(res["body"])
        last = f"{res['status']}: {res['body'][:120]}"
        page.wait_for_timeout(int((delay + attempt) * 1000))
    raise RuntimeError(f"fetch başarısız ({path}): {last}")


def league_name(page, tournament_id: int, delay: float) -> str | None:
    try:
        data = fetch_json(page, f"/api/v1/unique-tournament/{tournament_id}", delay)
        return (data.get("uniqueTournament") or {}).get("name")
    except Exception:  # noqa: BLE001
        return None


def list_seasons(page, tournament_id: int, delay: float) -> list[tuple[int, str]]:
    """Ligin sezonlarını (id, yıl) olarak, en yeni önce döner."""
    data = fetch_json(page, f"/api/v1/unique-tournament/{tournament_id}/seasons", delay)
    seasons = data.get("seasons", [])
    if not seasons:
        raise RuntimeError(f"Lig {tournament_id} için sezon bulunamadı")
    return [(s["id"], s.get("year", "")) for s in seasons]


def season_has_stats(page, tournament_id: int, season_id: int, delay: float) -> bool:
    """Sezonun istatistiği var mı — ucuz test (sadece 1. sayfa, 10 kayıt)."""
    path = (f"/api/v1/unique-tournament/{tournament_id}/season/{season_id}/statistics"
            f"?limit=10&offset=0&order=-rating&accumulation=total&fields=rating")
    try:
        return bool(fetch_json(page, path, delay).get("results"))
    except Exception:  # noqa: BLE001
        return False


def pick_season_and_stats(page, tournament_id: int, delay: float,
                          forced_season: int | None, forced_label: str,
                          season_back: int = 0) -> tuple[int, str, list[dict]]:
    """İstatistiği DOLU olan sezonu seçer. En yeni sezondan başlar; boşsa
    (26/27 gibi henüz başlamamış) bir önceki tamamlanmış sezona düşer.
    season_back=N ise en yeni dolu sezondan N sezon GERİYE gider (tarihsel
    çekim: 1 = bir önceki sezon, 2 = iki önceki). Seçilen sezonun istatistik
    listesini de döndürür (çift çekim olmasın)."""
    if forced_season:
        return forced_season, forced_label, scrape_statistics(page, tournament_id, forced_season, delay)

    candidates = list_seasons(page, tournament_id, delay)
    filled_seen = 0
    for sid, label in candidates[:4 + season_back * 2]:
        if not season_has_stats(page, tournament_id, sid, delay):
            print(f"    sezon {label} (id={sid}) boş — geçiliyor")
            continue
        if filled_seen == season_back:
            return sid, label, scrape_statistics(page, tournament_id, sid, delay)
        print(f"    sezon {label} (id={sid}) dolu ama atlanıyor (--season-back {season_back})")
        filled_seen += 1
    # Hiçbirinde veri yoksa en yenisini boş döndür (edge-case).
    sid, label = candidates[0]
    return sid, label, []


def scrape_statistics(page, tournament_id: int, season_id: int, delay: float) -> list[dict]:
    fields = ",".join(STAT_FIELDS.keys())
    limit, offset, rows = 100, 0, []
    while True:
        path = (
            f"/api/v1/unique-tournament/{tournament_id}/season/{season_id}/statistics"
            f"?limit={limit}&offset={offset}&order=-rating&accumulation=total&fields={fields}"
        )
        data = fetch_json(page, path, delay)
        results = data.get("results", [])
        rows.extend(results)
        page_no, pages = data.get("page", 1), data.get("pages", 1)
        print(f"    istatistik sayfa {page_no}/{pages} ({len(results)} oyuncu)")
        if page_no >= pages or not results:
            break
        offset += limit
    return rows


def scrape_squad(page, team_id: int, delay: float) -> list[dict]:
    data = fetch_json(page, f"/api/v1/team/{team_id}/players", delay)
    return data.get("players", []) + data.get("foreignPlayers", [])


def _dob_from_ts(ts) -> date | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc).date()


def _age(dob: date | None) -> int | None:
    if dob is None:
        return None
    today = date.today()
    return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))


def _detailed_positions(player: dict) -> str | None:
    detailed = player.get("positionsDetailed")
    if isinstance(detailed, list) and detailed:
        parts = [d if isinstance(d, str) else d.get("position", "") for d in detailed]
        return ",".join(p for p in parts if p) or None
    return None


def _empty_row(sofascore_id: int, ctx: dict) -> dict:
    """Bir oyuncu-lig-sezon satırının tüm kolonlarını None ile başlatır + bağlam."""
    row = {c: None for c in ALL_COLUMNS}
    row["sofascore_id"] = sofascore_id
    row.update(ctx)  # tournament_id/name, season_id/label
    return row


def merge_league(page, tournament_id: int, season_id: int, season_label: str,
                 tname: str | None, stats: list[dict], delay: float,
                 skip_squads: bool) -> list[dict]:
    """Önceden çekilmiş statistics + squad birleşimi -> tek satır/oyuncu."""
    ctx = {
        "tournament_id": tournament_id, "tournament_name": tname,
        "season_id": season_id, "season_label": season_label,
    }
    rows: dict[int, dict] = {}

    # 1) İstatistikler (oynamış oyuncular) — pick_season_and_stats'ten geldi
    print(f"    toplam {len(stats)} oyuncu istatistiği")
    team_ids = set()
    for res in stats:
        p, t = res["player"], res.get("team", {})
        pid = p["id"]
        row = rows.setdefault(pid, _empty_row(pid, ctx))
        row["name"] = p.get("name")
        row["slug"] = p.get("slug")
        row["team_id"] = t.get("id")
        row["team_name"] = t.get("name")
        if p.get("slug"):
            row["profile_url"] = f"https://www.sofascore.com/player/{p['slug']}/{pid}"
        for jkey, col in STAT_FIELDS.items():
            row[col] = res.get(jkey)
        if t.get("id"):
            team_ids.add(t["id"])

    # 2) Kadrolar (kimlik + oynamamış yedek/genç oyuncular da dahil)
    if not skip_squads:
        print(f"    {len(team_ids)} takım kadrosu çekiliyor (kimlik zenginleştirme)...")
        for team_id in team_ids:
            try:
                squad = scrape_squad(page, team_id, delay)
            except Exception as exc:  # noqa: BLE001
                print(f"      takım {team_id} kadrosu alınamadı: {exc}")
                continue
            team_name = (squad[0].get("team") or {}).get("name") if squad else None
            for entry in squad:
                p = entry.get("player")
                if not p:
                    continue
                pid = p["id"]
                row = rows.setdefault(pid, _empty_row(pid, ctx))
                dob = _dob_from_ts(p.get("dateOfBirthTimestamp"))
                row["name"] = row["name"] or p.get("name")
                row["slug"] = row["slug"] or p.get("slug")
                row["short_name"] = p.get("shortName")
                row["position"] = p.get("position")
                row["detailed_positions"] = _detailed_positions(p)
                row["date_of_birth"] = dob
                row["age"] = _age(dob)
                row["height_cm"] = p.get("height")
                row["preferred_foot"] = p.get("preferredFoot")
                row["country"] = (p.get("country") or {}).get("name")
                row["jersey_number"] = p.get("jerseyNumber")
                row["market_value_eur"] = p.get("proposedMarketValue")
                if not row["team_id"]:
                    row["team_id"], row["team_name"] = team_id, team_name
                if p.get("slug") and not row["profile_url"]:
                    row["profile_url"] = f"https://www.sofascore.com/player/{p['slug']}/{pid}"

    return list(rows.values())


def upsert_players(engine: Engine, rows: list[dict]) -> int:
    if not rows:
        return 0
    placeholders = ", ".join(f":{c}" for c in ALL_COLUMNS)
    key_cols = {"sofascore_id", "tournament_id", "season_id"}
    updates = ", ".join(f"{c}=VALUES({c})" for c in ALL_COLUMNS if c not in key_cols)
    stmt = text(
        f"INSERT INTO players ({', '.join(ALL_COLUMNS)}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    # Her satırda tüm kolonlar mevcut olsun (eksikse None).
    norm = [{c: r.get(c) for c in ALL_COLUMNS} for r in rows]
    with engine.begin() as conn:
        conn.execute(stmt, norm)
    return len(norm)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sofascore -> tek players tablosu scraper")
    parser.add_argument("--config", default=str(CONFIG_DIR / "sofascore_leagues.yaml"))
    parser.add_argument("--leagues", help="Virgülle ayrılmış tournament id'leri (config'i override eder)")
    parser.add_argument("--season", type=int, help="Belirli season id (tüm ligler için)")
    parser.add_argument("--season-back", type=int, default=0,
                        help="En yeni dolu sezondan N geriye git (1=önceki sezon, 2=iki önceki). "
                             "Tarihsel çekimde --skip-squads önerilir (kimlik güncel sezondan gelir)")
    parser.add_argument("--delay", type=float, default=2.0, help="İstekler arası bekleme (saniye)")
    parser.add_argument("--headful", action="store_true", help="Tarayıcıyı görünür aç (debug)")
    parser.add_argument("--skip-squads", action="store_true",
                        help="Kadro çekmeyi atla (sadece istatistik; mevki/yaş/değer gelmez)")
    args = parser.parse_args()

    if args.leagues:
        leagues = [{"name": f"tid-{t.strip()}", "tournament_id": int(t.strip())}
                   for t in args.leagues.split(",")]
    else:
        cfg = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
        leagues = cfg.get("leagues", [])

    apply_schema()
    engine = get_engine()
    grand_total = 0

    with sync_playwright() as pw:
        browser, page = _launch(pw, args.headful)
        try:
            for idx, league in enumerate(leagues):
                tid = league["tournament_id"]
                label_cfg = str(league.get("name", tid))
                try:
                    if idx > 0:
                        refresh_clearance(page)  # oturumu taze tut (uzun koşu)
                    tname = league_name(page, tid, args.delay) or label_cfg
                    print(f"\n=== {tname} (tournament={tid}) ===")
                    forced_sid = args.season or league.get("season_id")
                    forced_label = str(league.get("season_label", ""))
                    sid, slabel, stats = pick_season_and_stats(
                        page, tid, args.delay, forced_sid, forced_label,
                        season_back=args.season_back)
                    print(f"    sezon: {sid} ({slabel})")
                    rows = merge_league(page, tid, sid, slabel, tname, stats, args.delay, args.skip_squads)
                    loaded = upsert_players(engine, rows)
                    grand_total += loaded
                    print(f"  -> {loaded} oyuncu players tablosuna yazıldı.")
                except Exception as exc:  # noqa: BLE001 - bir lig diğerlerini durdurmasın
                    print(f"  !! {label_cfg} (id={tid}) atlandı — hata: {exc}")
                    continue
        finally:
            browser.close()

    print(f"\nBitti. Toplam {grand_total} oyuncu-lig-sezon satırı işlendi.")


if __name__ == "__main__":
    main()
