"""Scouting modelleri (radar/performance/value) için ortak yardımcılar.

Veri: tek `players` tablosu (bir satır = oyuncu-lig-sezon). ARTIK 3 sezon
(23/24, 24/25, 25/26) barındırabilir — `load_players(season=...)` ile hangi
sezon havuzunun kullanılacağı seçilir (varsayılan "latest" = her ligin en
yeni sezonu; TEK-sezonlu eski DB'lerde eski davranışla birebir aynı sonuç
verir, geriye uyumlu).
"""
from __future__ import annotations

import re
import sys
from datetime import date
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

OUTPUT_DIR = Path(__file__).resolve().parent / "output"

# Saha oyuncusu attribute kolonları (kaleci setiyle karışmasın)
FIELD_ATTRS = ["attr_attacking", "attr_technical", "attr_tactical",
               "attr_defending", "attr_creativity"]
GK_ATTRS = ["attr_gk_saves", "attr_gk_anticipation",
            "attr_gk_ball_distribution", "attr_gk_aerial", "attr_tactical"]


def season_end_year(season_label) -> int | None:
    """'25/26' -> 2026, '2026' -> 2026, '2025/2026' -> 2026. Bilinmeyen format -> None.

    Sofascore sezon etiketleri lige göre değişir: Avrupa ligleri 'YY/YY',
    takvim-yılı ligleri (Brezilya/Arjantin gibi) tek 'YYYY'."""
    if not isinstance(season_label, str) or not season_label.strip():
        return None
    s = season_label.strip()
    m = re.match(r"^(\d{2})/(\d{2})$", s)
    if m:
        return 2000 + int(m.group(2))
    m = re.match(r"^(\d{4})/(\d{4})$", s)
    if m:
        return int(m.group(2))
    m = re.match(r"^(\d{4})$", s)
    if m:
        return int(m.group(1))
    return None


def add_season_age(df: pd.DataFrame, ref_month: int = 7, ref_day: int = 1) -> pd.DataFrame:
    """`season_age` kolonu ekler: date_of_birth + season_label'dan SEZONA GÖRE
    doğru yaş (sezon başı referans: 1 Temmuz). `age` kolonu her zaman SCRAPE
    GÜNÜNDEKİ yaştır — tarihsel (23/24, 24/25) satırlarda YANLIŞ olur; çok
    sezonlu analizde (trend, backtest) bunun yerine `season_age` kullanılmalı."""
    df = df.copy()
    end_years = df["season_label"].map(season_end_year)

    def calc(dob, end_year):
        if pd.isna(dob) or end_year is None:
            return None
        d = dob.date() if hasattr(dob, "date") else dob
        ref = date(int(end_year), ref_month, ref_day)
        return ref.year - d.year - ((ref.month, ref.day) < (d.month, d.day))

    df["season_age"] = [calc(dob, ey) for dob, ey in zip(df["date_of_birth"], end_years)]
    df["season_age"] = df["season_age"].where(df["season_age"].notna(), df["age"])
    return df


# Oyuncu-seviyesi kimlik alanları (sezona göre değişmez) — tarihsel satırlara doldurulur
IDENTITY_COLS = ["name", "short_name", "date_of_birth", "position",
                 "detailed_positions", "country", "height_cm", "preferred_foot"]


def backfill_identity(df: pd.DataFrame) -> pd.DataFrame:
    """Tarihsel sezon satırları `--skip-squads` ile çekildiğinden kimlik (doğum
    tarihi, mevki, uyruk...) NULL'dur; sadece istatistik vardır. Bu fonksiyon her
    oyuncunun (sofascore_id) kimliği DOLU olan satırından diğer sezon satırlarına
    kopyalar → çok-sezon analizinde (trend) yaş/mevki hesaplanabilir olur."""
    df = df.copy()
    have = [c for c in IDENTITY_COLS if c in df.columns]
    for col in have:
        # grup içinde ilk dolu değeri al, tüm satırlara yay
        filled = df.groupby("sofascore_id")[col].transform(
            lambda s: s.ffill().bfill())
        df[col] = df[col].where(df[col].notna(), filled)
    return df


def load_players(min_minutes: int = 450, max_age: int | None = None,
                 require_attrs: bool = False, season: str = "latest",
                 derive_season_age: bool = False) -> pd.DataFrame:
    """Oyuncu-satır havuzu.

    season:
      "latest" (varsayılan) -> her ligde EN YENİ sezon (season_id en büyük);
                                oyuncu başına o sezonki en çok dakikalı satır.
                                Tek-sezonlu DB'de eski davranışla birebir aynıdır.
      "all"    -> TÜM sezonlar, dedup YOK (trend/backtest için çok-satır ham veri;
                                bir oyuncu birden fazla satırla gelir).
      "24/25" gibi spesifik etiket -> sadece o `season_label`'a eşit satırlar
                                (ligler arası format farkı olabilir, dikkatli kullan).
    """
    engine = get_engine()
    if season == "all":
        df = pd.read_sql("SELECT * FROM players WHERE minutes_played >= %(m)s",
                         engine, params={"m": min_minutes})
    elif season == "latest":
        df = pd.read_sql("""
            SELECT p.* FROM players p
            INNER JOIN (
                SELECT tournament_id, MAX(season_id) AS max_sid
                FROM players GROUP BY tournament_id
            ) latest ON p.tournament_id = latest.tournament_id
                     AND p.season_id = latest.max_sid
            WHERE p.minutes_played >= %(m)s
        """, engine, params={"m": min_minutes})
    else:
        df = pd.read_sql(
            "SELECT * FROM players WHERE minutes_played >= %(m)s AND season_label = %(s)s",
            engine, params={"m": min_minutes, "s": season})

    if season != "all":
        df = df.sort_values("minutes_played", ascending=False).drop_duplicates("sofascore_id")
    if derive_season_age:
        df = add_season_age(df)
    age_col = "season_age" if (derive_season_age and "season_age" in df.columns) else "age"
    if max_age is not None:
        df = df[df[age_col].notna() & (df[age_col] <= max_age)]
    if require_attrs:
        has_field = df[FIELD_ATTRS[0]].notna()
        has_gk = df["attr_gk_saves"].notna()
        df = df[has_field | has_gk]
    return df.reset_index(drop=True)


def load_fenerbahce(season: str = "latest") -> pd.DataFrame:
    if season == "all":
        df = pd.read_sql("SELECT * FROM players WHERE team_name LIKE '%%Fenerbah%%'",
                         get_engine())
        return df.reset_index(drop=True)
    df = pd.read_sql("""
        SELECT p.* FROM players p
        INNER JOIN (
            SELECT tournament_id, MAX(season_id) AS max_sid
            FROM players GROUP BY tournament_id
        ) latest ON p.tournament_id = latest.tournament_id AND p.season_id = latest.max_sid
        WHERE p.team_name LIKE '%%Fenerbah%%'
    """, get_engine())
    return df.sort_values("minutes_played", ascending=False).drop_duplicates(
        "sofascore_id").reset_index(drop=True)


def pct(series: pd.Series) -> pd.Series:
    """0-100 yüzdelik dilim (grup içi kıyas)."""
    return series.rank(pct=True, na_option="keep") * 100


# ---------------------------------------------------------------------------
# BGP v0 — doğrulanmış kalite/tahmin ekseni (BLUEPRINT §I.1)
# Katsayılar WP0.2'de 2024→2025 çiftinde öğrenildi, 2025→2026'da test edildi:
# test Pearson 0.493 > ham rating 0.469 > Genel_adj 0.315 (n=3022).
# Kaynak: analytics/salvage_composite.py + scouting/output/salvage_composite_report.md
# Genel_adj kalite ekseni olarak EMEKLİ (WP0.1: dış gerçeği rating'ten kötü tahmin).
BGP_COEF = {"bias": 3.5474, "rating": 0.4796, "Ilerletme": 0.0010}


def add_bgp(df: pd.DataFrame) -> pd.DataFrame:
    """BGP (Beklenen Gelecek Performans) v0 + mevki-içi yüzdeliği ekler.

    BGP = gelecek-sezon rating tahmini (doğrulanmış). BGP_pct = spos-içi 0-100.
    `Ilerletme` kolonu yoksa/NaN'sa katkısı nötr (50) alınır — ağırlığı zaten
    ihmal edilebilir, eksikliği skoru bozmasın."""
    r = pd.to_numeric(df["rating"], errors="coerce")
    if "Ilerletme" in df.columns:
        il = pd.to_numeric(df["Ilerletme"], errors="coerce").fillna(50.0)
    else:
        il = 50.0
    df["BGP"] = BGP_COEF["bias"] + BGP_COEF["rating"] * r + BGP_COEF["Ilerletme"] * il
    if "spos" in df.columns:
        df["BGP_pct"] = df.groupby("spos")["BGP"].transform(pct)
    else:
        df["BGP_pct"] = pct(df["BGP"])
    return df


def per90(df: pd.DataFrame, col: str) -> pd.Series:
    return df[col].fillna(0) / df["minutes_played"] * 90
