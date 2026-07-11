"""FM26 editor/advanced-search HTML veya CSV export'larını fm_players tablosuna yükler.

Kullanım:
    python etl/load_fm_export.py --input exports/

`exports/` klasöründeki her .html/.htm/.csv dosyası ayrı bir export batch'i
olarak işlenir (ör. ülke/lig bazlı export'lar), sonuçlar birleştirilip
`fm_uid` üzerinden upsert edilir. Aynı oyuncu birden fazla batch'te görünse bile
tek satıra iner.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402
from fm_attributes import normalize_header  # noqa: E402
from money_utils import parse_money  # noqa: E402

# CA/PA de attribute'lar gibi "-" (bilinmiyor) veya aralık ("150-160") içerebilir.
ABILITY_COLUMNS = {"current_ability", "potential_ability"}


def _read_export(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in (".html", ".htm"):
        tables = pd.read_html(path, encoding="utf-8")
        # FM export'u genelde tek tablo içerir; en çok kolona sahip olanı al.
        return max(tables, key=lambda t: t.shape[1])
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    raise ValueError(f"Desteklenmeyen dosya türü: {path}")


def _normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    mapping: dict[str, str] = {}
    for raw_col in df.columns:
        normalized = normalize_header(str(raw_col))
        if normalized:
            mapping[raw_col] = normalized
    df = df.rename(columns=mapping)
    # Eşlenemeyen kolonları at (FM view'a özgü, DB şemasında karşılığı olmayan alanlar).
    known = set(mapping.values())
    return df[[c for c in df.columns if c in known]]


def _parse_attribute_cell(value) -> int | None:
    """'15', '10-14' (scout belirsizliği), '-' (bilinmiyor) gibi hücreleri çözer."""
    if pd.isna(value):
        return None
    text_value = str(value).strip()
    if not text_value or text_value == "-":
        return None
    if "-" in text_value and not text_value.lstrip("-").isdigit():
        low, _, high = text_value.partition("-")
        try:
            return round((int(low.strip()) + int(high.strip())) / 2)
        except ValueError:
            return None
    try:
        return int(float(text_value))
    except ValueError:
        return None


def _parse_date_cell(value) -> date | None:
    if pd.isna(value):
        return None
    text_value = str(value).strip()
    if not text_value or text_value == "-":
        return None
    # FM export'ları hem ISO (2007-01-01) hem de gün.ay.yıl formatında gelebilir.
    dayfirst = bool(re.match(r"^\d{1,2}[./]\d{1,2}[./]\d{2,4}$", text_value))
    parsed = pd.to_datetime(text_value, dayfirst=dayfirst, errors="coerce")
    return parsed.date() if not pd.isna(parsed) else None


def _synthetic_uid(row: pd.Series) -> str:
    basis = f"{row.get('name', '')}|{row.get('dob', '')}|{row.get('club', '')}"
    return "gen-" + hashlib.md5(basis.encode("utf-8")).hexdigest()[:16]


def clean_dataframe(df: pd.DataFrame, import_batch: str) -> pd.DataFrame:
    df = _normalize_columns(df)
    if "name" not in df.columns:
        raise ValueError(f"'{import_batch}' export'unda 'Name' kolonu bulunamadı")

    attribute_cols = [c for c in df.columns if c in _attribute_column_set() or c in ABILITY_COLUMNS]
    for col in attribute_cols:
        df[col] = df[col].apply(_parse_attribute_cell)

    for col in ("wage_eur", "transfer_value_eur"):
        if col in df.columns:
            df[col] = df[col].apply(parse_money)

    for col in ("dob", "contract_expiry"):
        if col in df.columns:
            df[col] = df[col].apply(_parse_date_cell)

    if "age" in df.columns:
        df["age"] = pd.to_numeric(df["age"], errors="coerce").astype("Int64")

    if "fm_uid" not in df.columns or df["fm_uid"].isna().any():
        df["fm_uid"] = df.apply(
            lambda r: r["fm_uid"] if "fm_uid" in df.columns and pd.notna(r.get("fm_uid")) else _synthetic_uid(r),
            axis=1,
        )

    df["import_batch"] = import_batch
    return df.drop_duplicates(subset=["fm_uid"], keep="last")


def _attribute_column_set() -> set[str]:
    from fm_attributes import ATTRIBUTE_COLUMNS
    return set(ATTRIBUTE_COLUMNS)


def upsert_players(engine: Engine, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    columns = list(df.columns)
    placeholders = ", ".join(f":{c}" for c in columns)
    updates = ", ".join(f"{c}=VALUES({c})" for c in columns if c != "fm_uid")
    stmt = text(
        f"INSERT INTO fm_players ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    # object dtype'a çevirmeden .where(cond, None) sayısal kolonlarda None'ı
    # tekrar NaN'a çevirir (dtype korunuyor) — MySQL "nan can not be used" hatası verir.
    records = df.astype(object).where(pd.notna(df), None).to_dict(orient="records")
    with engine.begin() as conn:
        conn.execute(stmt, records)
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="FM26 export dosyalarını fm_players'a yükle")
    parser.add_argument("--input", required=True, help="Export dosyalarının bulunduğu klasör")
    args = parser.parse_args()

    input_dir = Path(args.input)
    export_files = sorted(
        p for p in input_dir.glob("*") if p.suffix.lower() in (".html", ".htm", ".csv")
    )
    if not export_files:
        print(f"'{input_dir}' içinde .html/.htm/.csv export dosyası bulunamadı.")
        return

    apply_schema()
    engine = get_engine()
    total = 0
    for path in export_files:
        raw_df = _read_export(path)
        cleaned = clean_dataframe(raw_df, import_batch=path.name)
        loaded = upsert_players(engine, cleaned)
        total += loaded
        print(f"{path.name}: {loaded} oyuncu işlendi")
    print(f"Toplam: {total} oyuncu satırı fm_players tablosuna upsert edildi.")


if __name__ == "__main__":
    main()
