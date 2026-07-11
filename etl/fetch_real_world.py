"""FBref / Transfermarkt gibi açık kaynak sitelerden gerçek dünya oyuncu
verisini çekip real_world_stats tablosuna yükler.

Bu siteler bot trafiğini engelleyebilir (403 dönebilir). Her kaynak için ya
canlı bir `url` (rate-limit'li, cache'li çekilir) ya da tarayıcıda elle
kaydedilmiş bir `local_file` (Ctrl+S ile "Web Page, Complete") kullanılabilir
— engellenirse ikinci yönteme geçilir, kod tarafında değişiklik gerekmez.

Kullanım:
    python etl/fetch_real_world.py --config config/data_sources.yaml
"""
from __future__ import annotations

import argparse
import hashlib
import sys
from io import StringIO
from pathlib import Path

import pandas as pd
import yaml
from bs4 import BeautifulSoup
from sqlalchemy import text
from sqlalchemy.engine import Engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402
from money_utils import parse_money  # noqa: E402
from scrape_utils import get_html  # noqa: E402


def _load_html(entry: dict, delay_seconds: float) -> str:
    if "local_file" in entry and entry["local_file"]:
        return Path(entry["local_file"]).read_text(encoding="utf-8")
    return get_html(entry["url"], delay_seconds)


def _flatten_columns(df: pd.DataFrame) -> pd.DataFrame:
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [str(col[-1]) for col in df.columns]
    return df


def _slugify(*parts: str) -> str:
    basis = "|".join(parts)
    return hashlib.md5(basis.encode("utf-8")).hexdigest()[:16]


def parse_fbref_standard_stats(html: str, season: str) -> pd.DataFrame:
    """FBref, ekstra tabloları HTML yorum satırı içinde saklar; önce açıyoruz."""
    unwrapped = html.replace("<!--", "").replace("-->", "")
    tables = pd.read_html(StringIO(unwrapped))
    candidates = [t for t in tables if "Player" in _flatten_columns(t.copy()).columns]
    if not candidates:
        raise ValueError("FBref sayfasında 'Player' kolonlu bir tablo bulunamadı")
    df = _flatten_columns(max(candidates, key=lambda t: t.shape[0]).copy())
    df = df[df["Player"].notna() & (df["Player"] != "Player")]

    rename_map = {
        "Player": "name", "Nation": "nationality", "Squad": "club",
        "Min": "minutes", "MP": "appearances", "Gls": "goals",
        "Ast": "assists", "xG": "xg", "xAG": "xa",
    }
    df = df.rename(columns=rename_map)
    keep = [c for c in rename_map.values() if c in df.columns]
    df = df[keep].copy()

    if "nationality" in df.columns:
        df["nationality"] = df["nationality"].astype(str).str.split().str[-1]

    for col in ("minutes", "appearances", "goals", "assists", "xg", "xa"):
        if col in df.columns:
            df[col] = pd.to_numeric(
                df[col].astype(str).str.replace(",", ""), errors="coerce"
            )

    df["source"] = "fbref"
    df["season"] = season
    df["source_player_id"] = [
        _slugify(name, club) for name, club in zip(df["name"], df.get("club", ""))
    ]
    return df


def parse_transfermarkt_squad(html: str, season: str) -> pd.DataFrame:
    soup = BeautifulSoup(html, "lxml")
    table = soup.find("table", class_="items")
    if table is None:
        raise ValueError("Transfermarkt sayfasında 'items' class'lı kadro tablosu bulunamadı")

    rows = []
    for row in table.find_all("tr", class_=["odd", "even"]):
        # İsim td.posrela'nın herhangi bir yerindeki ilk title'lı <a> değil,
        # spesifik olarak table.inline-table > td.hauptlink > a olmalı:
        # - bazı oyuncularda bu <a>'nın title attribute'u yok (sadece metin).
        # - kiralıktan dönen/yeni transfer oyuncularda td.posrela içinde daha
        #   önce başka bir title'lı <a> (kulüp rozeti/tooltip) geçebiliyor,
        #   genel bir "ilk title'lı <a>" araması onu yanlışlıkla yakalıyordu.
        name_link = row.select_one("td.posrela table.inline-table td.hauptlink a")
        if name_link is None:
            continue
        name = name_link.get_text(strip=True)
        profile_url = "https://www.transfermarkt.com" + name_link["href"] if name_link.get("href") else None

        club_tag = soup.find("h1")
        club = club_tag.get_text(strip=True) if club_tag else None

        flag_imgs = row.find_all("img", class_="flaggenrahmen")
        nationality = flag_imgs[0]["title"] if flag_imgs else None

        value_tag = row.find("td", class_="rechts hauptlink")
        market_value = parse_money(value_tag.get_text(strip=True)) if value_tag else None

        rows.append({
            "name": name, "club": club, "nationality": nationality,
            "market_value_eur": market_value, "profile_url": profile_url,
        })

    df = pd.DataFrame(rows)
    df = df[df["name"].notna() & (df["name"] != "")]
    df["source"] = "transfermarkt"
    df["season"] = season
    df["source_player_id"] = [
        _slugify(name, str(club)) for name, club in zip(df["name"], df.get("club", ""))
    ]
    return df


PARSERS = {
    "fbref:standard_stats": parse_fbref_standard_stats,
    "transfermarkt:squad_market_value": parse_transfermarkt_squad,
}


def upsert_real_world_stats(engine: Engine, df: pd.DataFrame) -> int:
    if df.empty:
        return 0
    columns = list(df.columns)
    placeholders = ", ".join(f":{c}" for c in columns)
    updates = ", ".join(
        f"{c}=VALUES({c})" for c in columns
        if c not in ("source", "source_player_id", "season")
    )
    stmt = text(
        f"INSERT INTO real_world_stats ({', '.join(columns)}) VALUES ({placeholders}) "
        f"ON DUPLICATE KEY UPDATE {updates}"
    )
    # df.where(pd.notna(df), None) NaN'ı None'a çevirmez: sayısal (float64)
    # kolonlarda pandas None'ı tekrar NaN'a dönüştürür (dtype korunuyor).
    # Önce object dtype'a çevirmek None'ın gerçekten kalıcı olmasını sağlar.
    records = df.astype(object).where(pd.notna(df), None).to_dict(orient="records")
    with engine.begin() as conn:
        conn.execute(stmt, records)
    return len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Açık kaynak gerçek dünya verisini çek ve yükle")
    parser.add_argument("--config", required=True, help="config/data_sources.yaml dosya yolu")
    parser.add_argument("--delay", type=float, default=3.0, help="İstekler arası bekleme (saniye)")
    args = parser.parse_args()

    config = yaml.safe_load(Path(args.config).read_text(encoding="utf-8"))
    apply_schema()
    engine = get_engine()

    total = 0
    failures = []
    for entry in config.get("sources", []):
        key = f"{entry['source']}:{entry['kind']}"
        parse_fn = PARSERS.get(key)
        if parse_fn is None:
            print(f"Atlandı (bilinmeyen kaynak/kind): {key}")
            continue
        label = entry.get("url") or entry.get("local_file")
        try:
            html = _load_html(entry, args.delay)
            df = parse_fn(html, entry["season"])
            loaded = upsert_real_world_stats(engine, df)
        except Exception as exc:  # noqa: BLE001 - bir kaynağın hatası diğerlerini engellemesin
            print(f"{key} ({label}): BAŞARISIZ — {exc}")
            failures.append(label)
            continue
        total += loaded
        print(f"{key} ({label}): {loaded} satır işlendi")

    print(f"Toplam: {total} satır real_world_stats tablosuna upsert edildi.")
    if failures:
        print(
            f"{len(failures)} kaynak başarısız oldu (muhtemelen bot engeli): {failures}. "
            "Bu kaynaklar için tarayıcıda sayfayı açıp Ctrl+S ile kaydedip config'te "
            "`local_file` alanını kullanmayı dene."
        )


if __name__ == "__main__":
    main()
