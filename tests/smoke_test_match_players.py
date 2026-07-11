"""match_players.py'nin build_matches() fonksiyonunu bellek-içi (DB'siz) test eder.

Kullanım:
    python tests/smoke_test_match_players.py
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etl.match_players import build_matches, normalize_name  # noqa: E402


def main() -> None:
    fm_df = pd.DataFrame([
        {"id": 1, "name": "Cengiz Under", "nationality": "Turkey", "dob": None, "club": "Fenerbahce"},
        {"id": 2, "name": "Edin Dzeko", "nationality": "Bosnia", "dob": None, "club": "Fenerbahce"},
        {"id": 3, "name": "Random Regen", "nationality": "England", "dob": None, "club": "Arsenal"},
        {"id": 4, "name": "Vinícius José Paixão de Oliveira Júnior", "nationality": "Brazil", "dob": None, "club": "Real Madrid"},
    ])
    fm_df["norm_name"] = fm_df["name"].apply(normalize_name)

    rw_df = pd.DataFrame([
        {"id": 101, "name": "Cengiz Ünder", "nationality": "TUR", "dob": None, "club": "Fenerbahce"},
        {"id": 102, "name": "Edin Džeko", "nationality": "BIH", "dob": None, "club": "Fenerbahce"},
        {"id": 103, "name": "Nobody Real", "nationality": "France", "dob": None, "club": "Unknown"},
        # Transfermarkt/FBref genelde kısa/bilinen ismi ("Vinícius Júnior") kullanır,
        # FM ise tam legal ismi verebilir — uyruk kodu da kasıtlı uyuşmuyor
        # (name_only fallback'i test etmek için).
        {"id": 104, "name": "Vinícius Júnior", "nationality": "BRA", "dob": None, "club": "Real Madrid"},
    ])
    rw_df["norm_name"] = rw_df["name"].apply(normalize_name)

    # Not: nationality kodları (TUR/BIH) fm_players'daki tam isimlerle
    # (Turkey/Bosnia) birebir eşleşmiyor — bu yüzden "name_only" fallback'e
    # düşmeleri beklenir, gerçek pipeline'da normalize edilmiş uyruk
    # kullanılabilir. Burada asıl test edilen: isim benzerliği doğru
    # oyuncuyu buluyor mu ve tamamen alakasız isim (regen/gerçek olmayan)
    # eşleşmiyor mu.
    matches = build_matches(fm_df, rw_df, min_score=80, auto_approve_threshold=95)
    print(matches.to_string())

    by_rw = {row["real_world_stat_id"]: row for _, row in matches.iterrows()}
    assert by_rw[101]["fm_player_id"] == 1, "Cengiz Ünder -> Cengiz Under eşleşmedi"
    assert by_rw[102]["fm_player_id"] == 2, "Edin Džeko -> Edin Dzeko eşleşmedi"
    assert 103 not in by_rw, "Nobody Real yanlışlıkla bir FM oyuncusuyla eşleşti"
    assert by_rw[104]["fm_player_id"] == 4, (
        "Kısa/bilinen isim ('Vinícius Júnior') tam legal isimle ('Vinícius José...') eşleşmedi"
    )

    print("\nTüm testler geçti.")


if __name__ == "__main__":
    main()
