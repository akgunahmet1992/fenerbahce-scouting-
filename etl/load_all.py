"""Tüm ETL adımlarını sırayla çalıştıran orkestratör: şema → FM26 export →
gerçek dünya verisi → fuzzy eşleştirme. Her adım kendi başına da idempotent
olduğu için bu script güvenle tekrar tekrar çalıştırılabilir.

Kullanım:
    python etl/load_all.py --fm-exports exports/ --data-sources config/data_sources.yaml
    python etl/load_all.py --fm-exports exports/ --skip-real-world --skip-match
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema  # noqa: E402

ETL_DIR = Path(__file__).resolve().parent


def _run_step(description: str, args: list[str]) -> None:
    print(f"\n=== {description} ===")
    result = subprocess.run([sys.executable, *args])
    if result.returncode != 0:
        raise SystemExit(f"'{description}' adımı {result.returncode} koduyla başarısız oldu.")


def main() -> None:
    parser = argparse.ArgumentParser(description="ETL adımlarını sırayla çalıştır")
    parser.add_argument("--fm-exports", help="FM26 export dosyalarının bulunduğu klasör (ör. exports/)")
    parser.add_argument("--data-sources", help="fetch_real_world.py için config yolu (ör. config/data_sources.yaml)")
    parser.add_argument("--skip-fm", action="store_true", help="FM26 export yüklemeyi atla")
    parser.add_argument("--skip-real-world", action="store_true", help="Gerçek dünya veri çekmeyi atla")
    parser.add_argument("--skip-match", action="store_true", help="Fuzzy eşleştirmeyi atla")
    args = parser.parse_args()

    print("Şema kontrol ediliyor / oluşturuluyor...")
    apply_schema()

    if not args.skip_fm:
        if not args.fm_exports:
            raise SystemExit("--fm-exports verilmedi (ör. --fm-exports exports/). Atlamak için --skip-fm kullan.")
        _run_step(
            "FM26 export yükleme",
            [str(ETL_DIR / "load_fm_export.py"), "--input", args.fm_exports],
        )

    if not args.skip_real_world:
        if not args.data_sources:
            raise SystemExit(
                "--data-sources verilmedi (ör. --data-sources config/data_sources.yaml). "
                "Atlamak için --skip-real-world kullan."
            )
        _run_step(
            "Gerçek dünya verisi çekme",
            [str(ETL_DIR / "fetch_real_world.py"), "--config", args.data_sources],
        )

    if not args.skip_match:
        _run_step("Fuzzy oyuncu eşleştirme", [str(ETL_DIR / "match_players.py")])

    print("\nTüm adımlar tamamlandı.")


if __name__ == "__main__":
    main()
