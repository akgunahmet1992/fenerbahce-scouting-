"""fetch_real_world.py parser fonksiyonlarını sentetik örnek HTML'lerle
doğrulayan bağımsız smoke test (MySQL bağlantısı gerektirmez).

Kullanım:
    python tests/smoke_test_parsers.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etl.fetch_real_world import parse_fbref_standard_stats, parse_transfermarkt_squad  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"


def main() -> None:
    fbref_html = (FIXTURES / "fbref_sample.html").read_text(encoding="utf-8")
    fbref_df = parse_fbref_standard_stats(fbref_html, season="2025-2026")
    print("=== FBref parse sonucu ===")
    print(fbref_df.to_string())
    assert len(fbref_df) == 2, f"Beklenen 2 satır, gelen: {len(fbref_df)}"
    assert fbref_df.iloc[0]["name"] == "Test Forward"
    assert fbref_df.iloc[0]["goals"] == 18
    assert fbref_df.iloc[0]["nationality"] == "TUR"

    tm_html = (FIXTURES / "transfermarkt_sample.html").read_text(encoding="utf-8")
    tm_df = parse_transfermarkt_squad(tm_html, season="2025-2026")
    print("\n=== Transfermarkt parse sonucu ===")
    print(tm_df.to_string())
    assert len(tm_df) == 3, f"Beklenen 3 satır, gelen: {len(tm_df)}"
    by_name = tm_df.set_index("name")
    assert by_name.loc["Ederson", "market_value_eur"] == 10_000_000.0
    assert by_name.loc["Ederson", "nationality"] == "Brazil"
    assert by_name.loc["Ederson", "profile_url"] == "https://www.transfermarkt.com/ederson/profil/spieler/1"
    # Kiralıktan dönen oyuncunun adı, önündeki "Returned after loan..." rozet
    # tooltip'i değil, gerçek isim olmalı (daha önce yakalanan bug).
    assert "Dominik Livakovic" in by_name.index, "Loan rozeti isim yerine yanlışlıkla yakalanmış olabilir"
    assert pd.isna(by_name.loc["No Value Player", "market_value_eur"]), "'-' değeri eksik (NaN/None) olmalı"

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
