"""Proje genelinde paylaşılan MySQL bağlantısı (.env'den okunur)."""
from __future__ import annotations

import os
import re
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import Engine, create_engine, text

SQL_DIR = Path(__file__).parent / "sql"

load_dotenv(Path(__file__).parent / ".env")

_engine: Engine | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        user = os.environ["DB_USER"]
        password = os.environ["DB_PASSWORD"]
        host = os.environ.get("DB_HOST", "127.0.0.1")
        port = os.environ.get("DB_PORT", "3306")
        name = os.environ["DB_NAME"]
        url = f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}?charset=utf8mb4"
        _engine = create_engine(url, pool_pre_ping=True)
    return _engine


def check_connection() -> None:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))


def ensure_database() -> None:
    """DB_NAME veritabanı yoksa oluşturur (sunucuya DB seçmeden bağlanır)."""
    user = os.environ["DB_USER"]
    password = os.environ["DB_PASSWORD"]
    host = os.environ.get("DB_HOST", "127.0.0.1")
    port = os.environ.get("DB_PORT", "3306")
    name = os.environ["DB_NAME"]
    admin_url = f"mysql+pymysql://{user}:{password}@{host}:{port}/?charset=utf8mb4"
    admin_engine = create_engine(admin_url, pool_pre_ping=True)
    with admin_engine.connect() as conn:
        conn.execute(text(
            f"CREATE DATABASE IF NOT EXISTS `{name}` "
            "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"
        ))
        conn.commit()
    admin_engine.dispose()


def apply_schema() -> None:
    """sql/ altındaki .sql dosyalarını dosya adı sırasına göre çalıştırır.
    `001_schema_players.sql` CREATE TABLE IF NOT EXISTS ile zaten idempotent.
    `002_add_advanced_stats.sql` gibi ADD COLUMN dosyaları MySQL'de IF NOT EXISTS
    desteklemez -> ikinci çalıştırmada "Duplicate column" hatası beklenir ve
    (kolonlar zaten eklendiği için) güvenle atlanır; böylece apply_schema()
    her scraper koşusunda tekrar çağrılsa da kırılmaz."""
    ensure_database()
    engine = get_engine()
    for sql_file in sorted(SQL_DIR.glob("*.sql")):
        script = sql_file.read_text(encoding="utf-8")
        statements = [s.strip() for s in re.split(r";\s*\n", script) if s.strip()]
        for statement in statements:
            try:
                with engine.begin() as conn:
                    conn.execute(text(statement))
            except Exception as exc:  # noqa: BLE001
                msg = str(exc)
                if "uplicate column" in msg or "1060" in msg:
                    print(f"  [{sql_file.name}] kolon(lar) zaten var, atlanıyor.")
                    continue
                raise
