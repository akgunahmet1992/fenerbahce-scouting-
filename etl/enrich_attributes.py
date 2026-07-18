"""Sofascore "Attribute Overview" (yetenek radarı) zenginleştirmesi.

`players` tablosundaki oyuncular için Sofascore'un beşgen attribute skorlarını
(0-100) çekip ilgili kolonlara yazar. Endpoint oyuncu-başınadır
(/api/v1/player/{id}/attribute-overviews), lig-toplu değildir → binlerce istek.

Bu yüzden **kaldığı yerden devam eder (resumable)**: yalnızca `attr_checked_at`
NULL olan oyuncuları işler. Bir oyuncu çekildikten sonra (boş dönse bile)
`attr_checked_at` işaretlenir, tekrar denenmez. Kesilirse tekrar çalıştır.

Attribute setleri mevkiye göre değişir:
- Saha oyuncuları: attacking, technical, tactical, defending, creativity
- Kaleciler: tactical, saves, anticipation, ballDistribution, aerial

Ön koşul: `python -m playwright install chromium` (bir kez).
Ayrıca `players` tablosuna attribute kolonları eklenmiş olmalı (ALTER TABLE —
bkz. README / sql/001_schema_players.sql).

Kullanım:
    python etl/enrich_attributes.py                       # min-minutes 450, tüm ligler
    python etl/enrich_attributes.py --leagues 52 --limit 200
    python etl/enrich_attributes.py --min-minutes 900     # sadece çok oynayanlar
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from playwright.sync_api import sync_playwright
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from etl.sofascore_scraper import _FETCH_JS, _launch, refresh_clearance  # noqa: E402

# JSON anahtarı -> players kolonu. Mevcut olan anahtarlar yazılır (mevkiye göre
# farklı set gelir); tactical hem saha hem kaleci setinde vardır.
ATTR_KEYMAP = {
    "attacking": "attr_attacking",
    "technical": "attr_technical",
    "tactical": "attr_tactical",
    "defending": "attr_defending",
    "creativity": "attr_creativity",
    "saves": "attr_gk_saves",
    "anticipation": "attr_gk_anticipation",
    "ballDistribution": "attr_gk_ball_distribution",
    "aerial": "attr_gk_aerial",
}
ATTR_COLUMNS = list(ATTR_KEYMAP.values())


def select_player_ids(engine, min_minutes: int, leagues: list[int] | None, limit: int) -> list[int]:
    """attr_checked_at NULL + yeterli dakikaya sahip DISTINCT sofascore_id'ler."""
    where = ["attr_checked_at IS NULL", "minutes_played >= :min"]
    params: dict = {"min": min_minutes, "lim": limit}
    if leagues:
        placeholders = ", ".join(f":l{i}" for i in range(len(leagues)))
        where.append(f"tournament_id IN ({placeholders})")
        params.update({f"l{i}": tid for i, tid in enumerate(leagues)})
    sql = (
        f"SELECT sofascore_id FROM players WHERE {' AND '.join(where)} "
        f"GROUP BY sofascore_id ORDER BY MAX(minutes_played) DESC LIMIT :lim"
    )
    with engine.connect() as conn:
        return [r[0] for r in conn.execute(text(sql), params)]


def fetch_attribute_json(page, pid: int, delay: float, retries: int = 3):
    """Attribute-overview'a özel fetch: 404 KALICI kabul edilir (bu oyuncu için
    Sofascore'un attribute hesaplamadığı anlamına gelir — bkz. proje geçmişindeki
    335-oyuncu vakası) → retry YAPILMAZ, hemen sonuç dönülür. Diğer durumlarda
    (429/5xx/ağ hatası) normal retry uygulanır (sofascore_scraper.fetch_json ile
    aynı mantık, sadece 404'te kısa devre).

    Döner: (data, None) başarılıysa; (None, "404") kalıcı veri-yoksa;
    (None, hata_metni) diğer (geçici olabilir, tekrar denenebilir) hatalarda."""
    path = f"/api/v1/player/{pid}/attribute-overviews"
    last = None
    for attempt in range(retries):
        res = page.evaluate(_FETCH_JS, path)
        if res["status"] == 200:
            page.wait_for_timeout(int(delay * 1000))
            return json.loads(res["body"]), None
        if res["status"] == 404:
            page.wait_for_timeout(int(delay * 1000))
            return None, "404"
        last = f"{res['status']}: {res['body'][:120]}"
        page.wait_for_timeout(int((delay + attempt) * 1000))
    return None, last or "bilinmeyen hata"


def fetch_attribute_json(page, pid: int, delay: float, retries: int = 3):
    """attribute-overviews çeker.

    Dönüş: ("ok", json) | ("nodata", None) | ("error", mesaj).
    - 200 → veri var.
    - 404 → Sofascore bu oyuncu için attribute üretmemiş; KALICI, tekrar deneme
      (oyuncu attr_checked_at ile işaretlenip bir daha sorulmaz).
    - Diğer/timeout → geçici olabilir; retries kadar dener, sonra "error".
    """
    path = f"/api/v1/player/{pid}/attribute-overviews"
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


def parse_attributes(data: dict) -> dict[str, float]:
    """playerAttributeOverviews içinden yearShift==0 (güncel) kaydı ayıklar."""
    overviews = data.get("playerAttributeOverviews") or []
    current = next((o for o in overviews if o.get("yearShift") == 0), None)
    if current is None and overviews:
        current = overviews[0]
    if current is None:
        return {}
    return {col: current[jkey] for jkey, col in ATTR_KEYMAP.items() if jkey in current}


def update_player(engine, sofascore_id: int, attrs: dict[str, float]) -> None:
    """Bir oyuncunun TÜM lig-sezon satırlarına attribute'ları + checked_at yazar."""
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    set_parts = ["attr_checked_at = :checked"]
    params: dict = {"checked": now, "sid": sofascore_id}
    for col in ATTR_COLUMNS:
        if col in attrs:
            set_parts.append(f"{col} = :{col}")
            params[col] = attrs[col]
    sql = f"UPDATE players SET {', '.join(set_parts)} WHERE sofascore_id = :sid"
    with engine.begin() as conn:
        conn.execute(text(sql), params)


def main() -> None:
    parser = argparse.ArgumentParser(description="Sofascore attribute overview zenginleştirme")
    parser.add_argument("--min-minutes", type=int, default=450,
                        help="En az bu kadar dakika oynamış oyuncular (varsayılan 450)")
    parser.add_argument("--leagues", help="Virgüllü tournament id filtresi (ör. 52,17)")
    parser.add_argument("--limit", type=int, default=100000, help="Bu koşuda en fazla oyuncu")
    parser.add_argument("--delay", type=float, default=1.5, help="İstekler arası bekleme (saniye)")
    parser.add_argument("--headful", action="store_true")
    args = parser.parse_args()

    leagues = [int(x) for x in args.leagues.split(",")] if args.leagues else None
    engine = get_engine()
    ids = select_player_ids(engine, args.min_minutes, leagues, args.limit)
    if not ids:
        print("İşlenecek oyuncu yok (hepsi zaten çekilmiş ya da filtreye uyan yok).")
        return
    print(f"{len(ids)} oyuncu işlenecek (attr_checked_at NULL, minutes >= {args.min_minutes}).")

    filled = empty = failed = 0
    with sync_playwright() as pw:
        browser, page = _launch(pw, args.headful)
        try:
            for i, pid in enumerate(ids, 1):
                if i > 1 and i % 40 == 1:
                    refresh_clearance(page)  # uzun koşuda oturumu taze tut
                try:
                    status, data = fetch_attribute_json(page, pid, args.delay)
                    if status == "ok":
                        attrs = parse_attributes(data)
                        update_player(engine, pid, attrs)  # attr_checked_at işaretlenir
                        if attrs:
                            filled += 1
                        else:
                            empty += 1
                    elif status == "nodata":
                        # 404: kalıcı veri yok -> işaretle, bir daha sorulmasın
                        update_player(engine, pid, {})
                        empty += 1
                    else:  # "error": geçici -> işaretleme, sonraki koşuda tekrar denenir
                        failed += 1
                        print(f"  oyuncu {pid} geçici hata: {data}")
                except Exception as exc:  # noqa: BLE001 - biri diğerlerini durdurmasın
                    failed += 1
                    print(f"  oyuncu {pid} hata: {exc}")
                if i % 25 == 0:
                    print(f"  ...{i}/{len(ids)} (dolu={filled}, boş={empty}, hata={failed})")
        finally:
            browser.close()

    print(f"\nBitti. {filled} oyuncu attribute'la dolduruldu, {empty} boş/veri yok "
          f"(işaretlendi, tekrar denenmez), {failed} geçici hata (sonraki koşuda tekrar).")


if __name__ == "__main__":
    main()
