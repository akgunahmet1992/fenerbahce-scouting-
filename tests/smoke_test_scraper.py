"""etl/scraper.py'nin gerçek parse_search_html() fonksiyonunu, gerçek bir
Transfermarkt yanıtından türetilmiş sentetik fixture ile test eder (ağ isteği
yapmaz). Fixture, canlı `--name` testinde alınan gerçek HTML yapısına göre
oluşturuldu (schnellsuche sonuç sayfası: isim `table.inline-table` içinde).

Kullanım:
    python tests/smoke_test_scraper.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from rapidfuzz import fuzz

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etl.match_players import normalize_name  # noqa: E402
from etl.scraper import parse_search_html  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def main() -> None:
    html = (FIXTURES / "transfermarkt_search_sample.html").read_text(encoding="utf-8")
    results = parse_search_html(html)
    print(results)

    assert len(results) == 2, f"Beklenen 2 sonuç, gelen: {len(results)}"
    assert results[0]["matched_name"] == "Kerem Aktürkoğlu"
    assert results[0]["nationality"] == "Türkiye"
    assert results[0]["club"] == "Fenerbahce"
    assert results[0]["profile_url"] == "https://www.transfermarkt.com/kerem-akturkoglu/profil/spieler/382528"

    real_score = fuzz.WRatio(normalize_name("Kerem Akturkoglu"), normalize_name(results[0]["matched_name"]))
    fake_score = fuzz.WRatio(normalize_name("Totally Made Up Regen Name"), normalize_name(results[0]["matched_name"]))
    print(f"real_score={real_score}, fake_score={fake_score}")
    assert real_score >= 85, "Aksan farkı olsa da gerçek isim yüksek skor almalı"
    assert fake_score < 85, "Alakasız/kurgusal isim düşük skor almalı"

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
