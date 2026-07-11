"""FM26'daki oyuncuların gerçek hayatta var olup olmadığını Transfermarkt'ın
hızlı arama ("schnellsuche") sonuçlarına bakarak doğrular — amaç regen'leri
(FM'in ürettiği kurgusal oyuncular) elemek.

Önemli notlar:
- Transfermarkt bot trafiğini engelleyebilir; bu yüzden bu araç TÜM dünya
  veritabanını (yüz binlerce oyuncu) değil, zaten daraltılmış bir aday
  listesini (ör. transfer_shortlist.py çıktısı, birkaç düzine-yüz oyuncu)
  doğrulamak için tasarlandı.
- Eğer FM26 veritabanını Pre-Game Editor'dan (herhangi bir save'i
  ilerletmeden) export ettiysen, veritabanında zaten regen YOKTUR — regen'ler
  sadece bir save yıllar ilerledikçe üretilir. Bu script asıl olarak,
  ilerlemiş bir save'ten export aldığın durumlar için düşünüldü.
- "Bulunamadı" = kesin regen anlamına gelmez; çok genç/az bilinen gerçek bir
  oyuncu da Transfermarkt'ta olmayabilir. Bu yüzden varsayılan davranış
  filtrelemek değil, `verified` kolonuyla işaretlemektir — silme kararını
  sen verirsin (`--exclude-unverified` ile otomatik eleyebilirsin).

Kullanım:
    python etl/scraper.py --input reports/shortlist.csv --output reports/shortlist_verified.csv
    python etl/scraper.py --name "Kerem Aktürkoğlu"
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
import urllib.parse
from pathlib import Path

import pandas as pd
from bs4 import BeautifulSoup
from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402
from etl.match_players import name_similarity, normalize_name  # noqa: E402
from scrape_utils import get_html  # noqa: E402

SEARCH_URL = "https://www.transfermarkt.com/schnellsuche/ergebnis/schnellsuche?query={query}"
VERIFIED_THRESHOLD = 85.0

# Bu araçla bulunan doğrulama kayıtları için sabit bir "season" değeri
# kullanılır (gerçek bir sezon verisi değil, sadece MySQL'in unique key'inde
# NULL != NULL sorununu önlemek için — NULL olsaydı her koşuda yeni satır
# eklenirdi, upsert çalışmazdı).
VERIFICATION_SEASON = "verification"


def parse_search_html(html: str) -> list[dict]:
    """Transfermarkt 'schnellsuche' (hızlı arama) sonuç sayfasını parse eder.

    Bu sayfa şablonu, kadro (kader) sayfasından farklıdır: isim `td.posrela`
    içinde değil, `table.inline-table` içindeki `td.hauptlink a[title]`
    linkinde bulunur — gerçek bir Transfermarkt yanıtıyla doğrulanmıştır.
    """
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table", class_="items")
    if table is None:
        return []

    tbody = table.find("tbody")
    # recursive=False: her satırın içindeki table.inline-table'ın kendi
    # <tr>'lerine inmesin (yoksa isim+kulüp satırları da ayrı "sonuç" sayılır).
    rows = tbody.find_all("tr", recursive=False) if tbody else []

    results = []
    for row in rows:
        name_link = row.select_one("table.inline-table a[title]")
        if name_link is None:
            continue
        matched_name = name_link["title"].strip()
        profile_url = "https://www.transfermarkt.com" + name_link["href"]

        flag_imgs = row.find_all("img", class_="flaggenrahmen")
        nationality = flag_imgs[0]["title"] if flag_imgs else None

        club_link = row.select_one("td.zentriert a[title]")
        club = club_link["title"] if club_link else None

        results.append({
            "matched_name": matched_name, "nationality": nationality,
            "club": club, "profile_url": profile_url,
        })
    return results


def search_transfermarkt(name: str, delay_seconds: float = 3.0) -> list[dict]:
    url = SEARCH_URL.format(query=urllib.parse.quote(name))
    html = get_html(url, delay_seconds)
    return parse_search_html(html)


def verify_player(name: str, delay_seconds: float = 3.0) -> dict:
    query_norm = normalize_name(name)
    candidates = search_transfermarkt(name, delay_seconds)
    if not candidates:
        return {
            "query_name": name, "verified": False, "match_confidence": 0.0,
            "matched_name": None, "matched_club": None, "matched_nationality": None,
            "profile_url": None,
            "note": "Transfermarkt'ta sonuç bulunamadı (regen olabilir ya da çok az bilinen bir oyuncu)",
        }

    best = max(candidates, key=lambda c: name_similarity(query_norm, normalize_name(c["matched_name"])))
    score = name_similarity(query_norm, normalize_name(best["matched_name"]))
    verified = score >= VERIFIED_THRESHOLD
    return {
        "query_name": name, "verified": verified, "match_confidence": round(score, 2),
        "matched_name": best["matched_name"], "matched_club": best["club"],
        "matched_nationality": best["nationality"], "profile_url": best["profile_url"],
        "note": "" if verified else "En yakın sonuç yeterince benzer değil — muhtemelen regen",
    }


def verify_players(names: list[str], delay_seconds: float = 3.0) -> pd.DataFrame:
    unique_names = list(dict.fromkeys(names))  # sırayı koru, tekrarları at
    rows = [verify_player(name, delay_seconds) for name in unique_names]
    return pd.DataFrame(rows)


def _extract_source_player_id(profile_url: str | None, fallback_name: str) -> str:
    """Transfermarkt profil linkinin sonundaki sayısal id'yi çıkarır
    (ör. '.../spieler/382528' -> '382528'); yoksa isimden kararlı bir id üretir."""
    if isinstance(profile_url, str):
        match = re.search(r"/(\d+)$", profile_url)
        if match:
            return match.group(1)
    return "tm-" + hashlib.md5(fallback_name.encode("utf-8")).hexdigest()[:16]


def upsert_verifications_to_db(engine: Engine, merged: pd.DataFrame) -> int:
    """Doğrulanmış (verified=True) satırları real_world_stats'a (source=
    'transfermarkt_search', link'iyle birlikte) yazar; satırda `fm_player_id`
    varsa aynı zamanda player_map'e bağlar. Doğrulanamamış satırlar DB'ye
    yazılmaz (yanlışlıkla silme/işaretleme riskini önlemek için) — eleme
    kararı `reports/transfer_shortlist.py --require-transfermarkt-match` gibi
    okuma-zamanlı bir filtreyle verilir, veri kaybına yol açmaz."""
    verified_rows = merged[merged["verified"].fillna(False)]
    if verified_rows.empty:
        return 0

    apply_schema()
    count = 0
    with engine.begin() as conn:
        for _, row in verified_rows.iterrows():
            source_player_id = _extract_source_player_id(row.get("profile_url"), row["matched_name"])
            conn.execute(text(
                "INSERT INTO real_world_stats "
                "(source, source_player_id, name, nationality, club, season, profile_url) "
                "VALUES ('transfermarkt_search', :spid, :name, :nat, :club, :season, :url) "
                "ON DUPLICATE KEY UPDATE name=VALUES(name), nationality=VALUES(nationality), "
                "club=VALUES(club), profile_url=VALUES(profile_url)"
            ), {
                "spid": source_player_id, "name": row["matched_name"],
                "nat": row.get("matched_nationality"), "club": row.get("matched_club"),
                "season": VERIFICATION_SEASON, "url": row.get("profile_url"),
            })
            real_world_stat_id = conn.execute(text(
                "SELECT id FROM real_world_stats "
                "WHERE source='transfermarkt_search' AND source_player_id=:spid AND season=:season"
            ), {"spid": source_player_id, "season": VERIFICATION_SEASON}).scalar()

            fm_player_id = row.get("fm_player_id")
            if pd.notna(fm_player_id):
                conn.execute(text(
                    "INSERT INTO player_map "
                    "(fm_player_id, real_world_stat_id, match_confidence, match_method, reviewed) "
                    "VALUES (:fm_id, :rw_id, :conf, 'transfermarkt_search', 1) "
                    "ON DUPLICATE KEY UPDATE match_confidence=VALUES(match_confidence), "
                    "match_method=VALUES(match_method), reviewed=VALUES(reviewed)"
                ), {"fm_id": int(fm_player_id), "rw_id": real_world_stat_id, "conf": float(row["match_confidence"])})
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description="Transfermarkt üzerinden oyuncu gerçekliği doğrulama")
    parser.add_argument("--name", help="Tek bir ismi doğrula")
    parser.add_argument("--input", help="'name' kolonu içeren CSV (ör. transfer_shortlist.py çıktısı)")
    parser.add_argument("--output", help="Doğrulama sonucunu CSV olarak kaydet")
    parser.add_argument("--delay", type=float, default=3.0)
    parser.add_argument(
        "--save-to-db", action="store_true",
        help="Doğrulanmış eşleşmeleri real_world_stats + player_map'e yaz (girdi CSV'sinde fm_player_id varsa bağlanır)",
    )
    args = parser.parse_args()

    if args.name:
        result = verify_player(args.name, args.delay)
        for key, value in result.items():
            print(f"{key}: {value}")
        return

    if not args.input:
        print("--name ya da --input parametrelerinden birini vermelisin.")
        return

    candidates_df = pd.read_csv(args.input)
    if "name" not in candidates_df.columns:
        print(f"'{args.input}' dosyasında 'name' kolonu bulunamadı.")
        return

    verified_df = verify_players(list(candidates_df["name"]), args.delay)
    merged = candidates_df.merge(verified_df, left_on="name", right_on="query_name", how="left")

    print(merged[["name", "verified", "match_confidence", "matched_club", "note"]].to_string(index=False))
    unverified_count = int((~merged["verified"].fillna(False)).sum())
    print(f"\n{len(merged)} isimden {unverified_count} tanesi doğrulanamadı (muhtemel regen).")

    if args.output:
        merged.to_csv(args.output, index=False)
        print(f"Sonuçlar kaydedildi: {args.output}")

    if args.save_to_db:
        saved = upsert_verifications_to_db(get_engine(), merged)
        print(f"{saved} doğrulanmış eşleşme real_world_stats/player_map'e yazıldı.")


if __name__ == "__main__":
    main()
