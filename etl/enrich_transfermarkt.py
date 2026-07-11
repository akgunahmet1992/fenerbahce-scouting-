"""Transfermarkt zenginleştirme — sözleşme bitişi, net mevki, piyasa değeri TRENDİ.

Sofascore sadece GÜNCEL piyasa değerini verir; burada Transfermarkt'ın kendi
piyasa değeri geçmişi (ceapi JSON) ile TREND (yükseliyor mu/düşüyor mu) ve
Bosman fırsatları (sözleşmesi yakında bitenler) eklenir. `players` tablosuna
oyuncu-seviyesi (attr_* ile aynı desen) yazılır — bir oyuncunun TÜM sezon
satırlarına aynı değer.

Canlı doğrulanmış yapı (Kerem Aktürkoğlu profiliyle test edildi, TAHMİN değil):
  - Sözleşme:  'Contract expires: <span class="data-header__content">DD/MM/YYYY'
  - Mevki:     'class="detail-position__position">Left Winger'
  - Güncel değer: 'data-header__market-value-wrapper' bloğu (€ + sayı + m/k)
  - Değer GEÇMİŞİ: temiz JSON API -
    https://www.transfermarkt.com/ceapi/marketValueDevelopment/graph/{id}
    -> {"list": [{"x": ms_timestamp, "y": value_eur, "datum_mw": "DD/MM/YYYY"}, ...]}

ÖLÇEK UYARISI: Transfermarkt bot trafiğine karşı hassas; TÜM oyuncu havuzunu
(binlerce) taramak yerine varsayılan olarak makul, daraltılmış bir havuz
işlenir (rating'e göre en iyi --limit kadar, ya da --input ile kendi
şortlistin). Resumable (tm_checked_at IS NULL) — birden çok koşuda tamamlanabilir.

Ön koşul: sql/003_add_transfermarkt.sql (apply_schema() zaten otomatik uygular).

Kullanım:
    python etl/enrich_transfermarkt.py                              # top 300 (rating), min 900 dk
    python etl/enrich_transfermarkt.py --input scouting/output/yerli_u23.xlsx --sheet Konsensus
    python etl/enrich_transfermarkt.py --limit 50 --delay 3
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, datetime
from pathlib import Path

import pandas as pd
import requests
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import apply_schema, get_engine  # noqa: E402
from etl.match_players import name_similarity, normalize_name  # noqa: E402
from etl.scraper import search_transfermarkt  # noqa: E402
from scrape_utils import HEADERS  # noqa: E402
from scrape_utils import get_html as _get_html  # noqa: E402

MATCH_THRESHOLD = 80.0


def safe_print(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def parse_tm_value(num_text: str, suffix: str) -> float | None:
    """'20.00' + 'm' -> 20000000.0, '350' + 'k' -> 350000.0."""
    if not num_text:
        return None
    num = float(num_text.replace(",", ""))
    suffix = (suffix or "").lower()
    if suffix == "m":
        return num * 1_000_000
    if suffix == "k":
        return num * 1_000
    return num


def parse_tm_date(date_text: str) -> date | None:
    m = re.search(r"(\d{2})/(\d{2})/(\d{4})", date_text or "")
    if not m:
        return None
    d, mo, y = map(int, m.groups())
    try:
        return date(y, mo, d)
    except ValueError:
        return None


def extract_profile_fields(html: str) -> dict:
    out = {"position": None, "contract_expiry": None, "market_value": None}
    m = re.search(r'Contract expires:.*?data-header__content">\s*([\d/]+)', html, re.DOTALL)
    if m:
        out["contract_expiry"] = parse_tm_date(m.group(1))
    for m in re.finditer(r'class="detail-position__position">\s*([^<\s][^<]*)', html):
        val = m.group(1).strip()
        if val:
            out["position"] = val
            break
    m = re.search(
        r'data-header__market-value-wrapper".*?waehrung">\s*€\s*</span>\s*'
        r'([\d.,]+)\s*<span class="waehrung">\s*(m|k)?', html, re.DOTALL)
    if m:
        out["market_value"] = parse_tm_value(m.group(1), m.group(2))
    return out


def fetch_value_history(player_id: str) -> list[dict]:
    url = f"https://www.transfermarkt.com/ceapi/marketValueDevelopment/graph/{player_id}"
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        return r.json().get("list", [])
    except Exception:  # noqa: BLE001
        return []


def nearest_value(history: list[dict], days_ago: int) -> float | None:
    """history[i]['x'] ms epoch; days_ago hedefine EN YAKIN noktayı bulur
    (±200 gün toleransla — daha uzaksa 'veri yok' say)."""
    if not history:
        return None
    target = datetime.now().timestamp() * 1000 - days_ago * 86_400_000
    best = min(history, key=lambda p: abs(p["x"] - target))
    return float(best["y"]) if abs(best["x"] - target) <= 200 * 86_400_000 else None


def pick_best_candidate(name: str, country, candidates: list[dict]) -> tuple[dict | None, float]:
    if not candidates:
        return None, 0.0
    norm_target = normalize_name(name)

    def score(c):
        s = name_similarity(norm_target, normalize_name(c["matched_name"]))
        nat = (c.get("nationality") or "").strip().lower()
        if country and nat and str(country).strip().lower() in nat:
            s += 5  # aynı uyruk -> hafif bonus, yaygın isim çakışmalarını azaltır
        return s

    best = max(candidates, key=score)
    return best, min(100.0, score(best))


def load_candidates(engine, args) -> pd.DataFrame:
    if args.input:
        path = Path(args.input)
        df_in = (pd.read_excel(path, sheet_name=args.sheet) if path.suffix in (".xlsx", ".xls")
                 else pd.read_csv(path))
        name_col = "Oyuncu" if "Oyuncu" in df_in.columns else "name"
        names = df_in[name_col].dropna().unique().tolist()
        if not names:
            return pd.DataFrame()
        placeholders = ", ".join(f":n{i}" for i in range(len(names)))
        params = {f"n{i}": n for i, n in enumerate(names)}
        q = text(f"SELECT * FROM players WHERE name IN ({placeholders}) "
                "AND tm_checked_at IS NULL")
        df = pd.read_sql(q, engine, params=params)
    else:
        df = pd.read_sql(
            text("SELECT * FROM players WHERE tm_checked_at IS NULL "
                "AND minutes_played >= :m ORDER BY rating DESC LIMIT :lim"),
            engine, params={"m": args.min_minutes, "lim": args.limit})
    if df.empty:
        return df
    return df.sort_values("minutes_played", ascending=False).drop_duplicates("sofascore_id")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=900)
    ap.add_argument("--limit", type=int, default=300)
    ap.add_argument("--input", help="CSV/xlsx (Oyuncu/name kolonu) - şortlist ile sınırla")
    ap.add_argument("--sheet", default=0, help="--input xlsx ise sekme adı/indeksi")
    ap.add_argument("--delay", type=float, default=2.5)
    args = ap.parse_args()

    apply_schema()
    engine = get_engine()
    df = load_candidates(engine, args)
    if df.empty:
        safe_print("Islenecek aday yok (hepsi tm_checked_at dolu olabilir ya da havuz bos)."); return
    safe_print(f"{len(df)} aday islenecek (resumable, tm_checked_at IS NULL).")

    update_sql = text("""
        UPDATE players SET
            tm_profile_url=:profile_url, tm_position_label=:position,
            tm_contract_expiry=:contract_expiry, tm_market_value_eur=:market_value,
            tm_value_6m_ago_eur=:v6m, tm_value_1y_ago_eur=:v1y,
            tm_value_trend_pct=:trend_pct, tm_match_confidence=:confidence,
            tm_checked_at=NOW()
        WHERE sofascore_id=:sid
    """)

    matched, done = 0, 0
    for _, row in df.iterrows():
        done += 1
        name, country = row["name"], row.get("country")
        payload = {"sid": int(row["sofascore_id"]), "profile_url": None, "position": None,
                  "contract_expiry": None, "market_value": None, "v6m": None, "v1y": None,
                  "trend_pct": None, "confidence": 0.0}
        try:
            candidates = search_transfermarkt(name, args.delay)
            best, conf = pick_best_candidate(name, country, candidates)
            payload["confidence"] = round(conf, 2)
            if best and conf >= MATCH_THRESHOLD:
                profile_url = best["profile_url"]
                payload["profile_url"] = profile_url
                html = _get_html(profile_url, args.delay)
                fields = extract_profile_fields(html)
                payload["position"] = fields["position"]
                payload["contract_expiry"] = fields["contract_expiry"]
                payload["market_value"] = fields["market_value"]

                pid_m = re.search(r"/(\d+)$", profile_url)
                if pid_m:
                    hist = fetch_value_history(pid_m.group(1))
                    payload["v6m"] = nearest_value(hist, 180)
                    payload["v1y"] = nearest_value(hist, 365)
                    if payload["v1y"] and payload["v1y"] > 0 and payload["market_value"]:
                        payload["trend_pct"] = round(
                            (payload["market_value"] - payload["v1y"]) / payload["v1y"] * 100, 2)
                matched += 1
        except Exception as exc:  # noqa: BLE001
            safe_print(f"  {name}: hata ({exc}), atlaniyor (tekrar denenebilir)")
            continue
        with engine.begin() as conn:
            conn.execute(update_sql, payload)
        if done % 20 == 0:
            safe_print(f"  {done}/{len(df)} islendi ({matched} eslesti)...")

    safe_print(f"\nBitti. {done} aday islendi, {matched} Transfermarkt'ta eslesti.")
    safe_print("Kontrol: SELECT name, tm_position_label, tm_contract_expiry, "
              "tm_market_value_eur, tm_value_trend_pct FROM players "
              "WHERE tm_checked_at IS NOT NULL ORDER BY tm_value_trend_pct DESC LIMIT 10;")


if __name__ == "__main__":
    main()
