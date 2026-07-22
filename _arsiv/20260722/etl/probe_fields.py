"""Sofascore alan doğrulama probu (Blueprint Gün 1, sorun S1).

Scraper'a eklenen ~30 gelişmiş alanın camelCase adları TAHMİN — bu script tek
bir ligde statistics endpoint'ine TÜM aday adları (alternatif yazımlar dahil)
sorar ve hangilerinin gerçekten veri döndürdüğünü raporlar. Yanlış ad sessizce
eksik kalır; bu prob olmadan büyük re-scrape'e girilmez.

DB GEREKTİRMEZ (sadece Playwright). Çıktıyı bana yapıştır → scraper'daki
STAT_FIELDS'i doğrulanmış adlarla düzeltirim, sonra re-scrape başlar.

Kullanım:
    python etl/probe_fields.py                 # Premier League (17) üzerinde
    python etl/probe_fields.py --league 52     # Süper Lig üzerinde
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etl.sofascore_scraper import (  # noqa: E402
    STAT_FIELDS, _launch, fetch_json, list_seasons,
)

# db_kolonu -> aday camelCase adları (ilk aday = scraper'daki mevcut tahmin).
# Orijinal 37 alan zaten canlı doğrulanmıştı; yine de hepsi probe edilir.
CANDIDATES: dict[str, list[str]] = {
    # Pas / kurulum
    "accurate_long_balls": ["accurateLongBalls"],
    "accurate_long_balls_pct": ["accurateLongBallsPercentage"],
    "total_crosses": ["totalCross", "totalCrosses"],
    "accurate_crosses": ["accurateCrosses", "accurateCross"],
    "accurate_crosses_pct": ["accurateCrossesPercentage"],
    "passes_own_half": ["accurateOwnHalfPasses", "ownHalfPasses",
                        "totalOwnHalfPasses", "accuratePassesOwnHalf"],
    "passes_opp_half": ["accurateOppositionHalfPasses", "oppositionHalfPasses",
                        "totalOppositionHalfPasses", "accuratePassesOppositionHalf"],
    "through_balls": ["throughBalls", "accurateThroughBalls", "totalThroughBalls"],
    "pass_to_assist": ["passToAssist", "passesToAssist", "secondAssists"],
    # İkili mücadele
    "total_duels_won": ["totalDuelsWon"],
    "total_duels_won_pct": ["totalDuelsWonPercentage"],
    "ground_duels_won": ["groundDuelsWon"],
    "ground_duels_won_pct": ["groundDuelsWonPercentage"],
    # Savunma / güvenlik
    "ball_recovery": ["ballRecovery", "ballRecoveries", "totalOwnHalfLosses"],
    "possession_won_att_third": ["possessionWonAttThird"],
    "dispossessed": ["dispossessed"],
    "fouls": ["fouls"],
    "offsides": ["offsides"],
    "error_lead_to_shot": ["errorLeadToShot", "errorsLeadToShot", "errorLeadToAShot"],
    "error_lead_to_goal": ["errorLeadToGoal", "errorsLeadToGoal", "errorLeadToAGoal"],
    "penalty_won": ["penaltyWon", "penaltiesWon"],
    "penalty_conceded": ["penaltyConceded", "penaltiesConceded"],
    # Şut detayı
    "shots_inside_box": ["shotFromInsideTheBox", "shotsFromInsideTheBox"],
    "goals_inside_box": ["goalsFromInsideTheBox", "goalsInsideTheBox"],
    "headed_goals": ["headedGoals"],
    "hit_woodwork": ["hitWoodwork"],
    # Kaleci detayı
    "high_claims": ["highClaims", "goodHighClaims"],
    "punches": ["punches"],
    "penalties_saved": ["penaltySave", "penaltiesSaved", "penaltySaves"],
    "runs_out": ["runsOut", "successfulRunsOut"],
    "accurate_goal_kicks": ["accurateGoalKicks", "goalKicks"],
}

BATCH = 20     # istek başına alan sayısı (URL makul kalsın)
SAMPLE = 100   # incelenecek oyuncu sayısı (1. sayfa)


def pick_filled_season(page, tid: int, delay: float) -> tuple[int, str]:
    """En yeni DOLU sezonu ucuz testle (limit=10) bulur."""
    for sid, label in list_seasons(page, tid, delay)[:6]:
        path = (f"/api/v1/unique-tournament/{tid}/season/{sid}/statistics"
                f"?limit=10&offset=0&order=-rating&accumulation=total&fields=rating")
        data = fetch_json(page, path, delay)
        if data.get("results"):
            return sid, label
    raise RuntimeError("Dolu sezon bulunamadı")


def probe(page, tid: int, sid: int, keys: list[str], delay: float) -> dict[str, int]:
    """Her aday alan için kaç oyuncuda non-null döndüğünü sayar."""
    counts = {k: 0 for k in keys}
    for i in range(0, len(keys), BATCH):
        batch = keys[i:i + BATCH]
        path = (f"/api/v1/unique-tournament/{tid}/season/{sid}/statistics"
                f"?limit={SAMPLE}&offset=0&order=-minutesPlayed&accumulation=total"
                f"&fields={','.join(batch)}")
        data = fetch_json(page, path, delay)
        results = data.get("results", [])
        print(f"  parti {i//BATCH + 1}: {len(batch)} alan, {len(results)} oyuncu")
        for res in results:
            for k in batch:
                if res.get(k) is not None:
                    counts[k] += 1
    return counts


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", type=int, default=17, help="tournament id (vars. 17=PL)")
    ap.add_argument("--delay", type=float, default=1.5)
    ap.add_argument("--headful", action="store_true")
    args = ap.parse_args()

    # Tüm adaylar + orijinal 37'nin adları (hepsi tek listede, tekrarsız)
    all_keys = list(dict.fromkeys(
        [k for cands in CANDIDATES.values() for k in cands] + list(STAT_FIELDS.keys())
    ))
    print(f"Toplam {len(all_keys)} aday alan probe edilecek (lig {args.league}).")

    with sync_playwright() as pw:
        browser, page = _launch(pw, args.headful)
        try:
            sid, label = pick_filled_season(page, args.league, args.delay)
            print(f"Sezon: {sid} ({label})\n")
            counts = probe(page, args.league, sid, all_keys, args.delay)
        finally:
            browser.close()

    print("\n================ RAPOR ================")
    print("--- YENİ ALANLAR (db_kolonu: aday -> oyuncu sayısı) ---")
    fixes, dead = [], []
    for col, cands in CANDIDATES.items():
        parts = [f"{c}={counts.get(c, 0)}" for c in cands]
        best = max(cands, key=lambda c: counts.get(c, 0))
        status = "OK" if counts.get(best, 0) > 0 else "YOK!"
        print(f"  {col:28} {' | '.join(parts)}   -> {status}")
        current_guess = cands[0]
        if counts.get(best, 0) > 0 and best != current_guess:
            fixes.append((col, current_guess, best))
        if counts.get(best, 0) == 0:
            dead.append(col)

    print("\n--- ORİJİNAL 37 ALAN (0 olan varsa sorun) ---")
    zeros = [k for k in STAT_FIELDS if counts.get(k, 0) == 0]
    print("  hepsi OK" if not zeros else f"  SIFIR dönenler: {', '.join(zeros)}")

    print("\n--- SONUÇ ---")
    if fixes:
        print("Scraper'da DÜZELTİLECEK eşlemeler:")
        for col, old, new in fixes:
            print(f"  {col}: '{old}' -> '{new}'")
    if dead:
        print(f"Hiçbir adayı dönmeyen kolonlar (scraper+SQL'den çıkarılabilir): {', '.join(dead)}")
    if not fixes and not dead:
        print("Tüm tahminler doğru — scraper değişikliği gerekmez, re-scrape'e hazır.")
    print("\nBu çıktıyı Claude'a yapıştır.")


if __name__ == "__main__":
    main()
