"""analytics ortak altyapısı: maç/oyuncu-sezon panelleri, temporal split, metrik deposu.

=== OPUS/SONNET NOTU ===
- season_end: '25/26' -> 2026 (scouting.common.season_end_year). "2025→2026
  tahmini" = feature'lar season_end=2025 satırlarından, hedef season_end=2026
  dk-ağırlıklı rating'i.
- OYNANABILIR: MIN_DK (varsayılan 450). DEĞİŞTİRİLEMEZ: hedef daima GELECEK
  sezonun dış gerçeği; test çiftinde (2025→2026) tuning YASAK (BLUEPRINT §I.1).
- Metrik deposu: her modül save_metric("ad", df[player_id, season_end, kolonlar])
  yazar; validate_v2 (S9) bunları birleştirir.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from scouting.common import season_end_year  # noqa: E402

OUT = ROOT / "analytics" / "output"
POS_GROUP = {"G": "GK", "D": "DEF", "M": "MID", "F": "FWD"}
MIN_DK = 450
# WP0.1/0.2 tarihsel referansları (players tablosu panelinde ölçülmüştü).
# v2 tablolarında baseline'lar AYNI panelden YENİDEN hesaplanır; bunlar bağlam.
REF = {"ham_rating": 0.469, "mv": 0.320, "bgp_v15": 0.493}


def s(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def write_report(name: str, content: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    p.write_text(content, encoding="utf-8")
    return p


def save_metric(name: str, df: pd.DataFrame) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT / f"m_{name}.csv", index=False)


def load_metric(name: str):
    p = OUT / f"m_{name}.csv"
    return pd.read_csv(p) if p.exists() else None


def load_player_matches(engine) -> pd.DataFrame:
    """player_matches + matches + players_dim birleşik ham maç paneli."""
    q = """SELECT pm.match_id, pm.player_id, pm.team_id, pm.position, pm.is_starter,
                  pm.minutes_played, pm.rating, pm.goals, pm.assists,
                  pm.expected_goals, pm.expected_assists, pm.total_passes,
                  pm.accurate_passes, pm.duels_won, pm.touches,
                  m.tournament_id, m.season_id, m.season_label, m.match_date,
                  m.home_team_id, m.away_team_id, m.home_score, m.away_score,
                  d.name AS player_name, d.position AS dim_position, d.date_of_birth
           FROM player_matches pm
           JOIN matches m ON m.match_id = pm.match_id
           LEFT JOIN players_dim d ON d.player_id = pm.player_id
           WHERE m.status = 'finished'"""
    df = pd.read_sql(q, engine)
    df["season_end"] = df["season_label"].map(season_end_year)
    return df


def player_seasons(pm: pd.DataFrame) -> pd.DataFrame:
    """Maç panelinden dk-ağırlıklı oyuncu-sezon paneli."""
    cols = ["player_id", "season_end", "dk", "mac", "rating_dk",
            "pos", "pos_group", "lig", "name", "dob"]
    d = pm[(pm["minutes_played"].notna()) & (pm["minutes_played"] > 0)].copy()
    if d.empty:
        return pd.DataFrame(columns=cols)
    dr = d[d["rating"].notna()].copy()
    dr["rx"] = dr["rating"] * dr["minutes_played"]
    r = dr.groupby(["player_id", "season_end"]).agg(
        rx=("rx", "sum"), rdk=("minutes_played", "sum"))
    base = d.groupby(["player_id", "season_end"]).agg(
        dk=("minutes_played", "sum"), mac=("match_id", "nunique"),
        pos=("dim_position", "first"), name=("player_name", "first"),
        lig=("tournament_id", lambda x: x.iloc[0]),
        dob=("date_of_birth", "first"))
    ps = base.join(r).reset_index()
    ps["rating_dk"] = ps["rx"] / ps["rdk"]
    ps["pos_group"] = ps["pos"].map(POS_GROUP)
    return ps[[c for c in cols if c in ps.columns] +
              [c for c in ps.columns if c not in cols]]


def add_age(ps: pd.DataFrame) -> pd.DataFrame:
    """Sezon-ortası yaş (season_end yılının 1 Ocak'ına göre)."""
    ps = ps.copy()
    dob = pd.to_datetime(ps["dob"], errors="coerce")
    ref = pd.to_datetime(ps["season_end"].astype("Int64").astype(str) + "-01-01",
                         errors="coerce")
    ps["yas"] = (ref - dob).dt.days / 365.25
    return ps


def season_pairs(ps: pd.DataFrame, min_dk: int = MIN_DK,
                 hedef_min_dk: int = None) -> dict:
    """t -> DataFrame(t sezonunun feature'ları + 'hedef' = t+1 rating_dk).
    Kullanım: pairs[2024] = öğrenme/tuning çifti, pairs[2025] = TEST çifti.
    hedef_min_dk: HEDEF sezonda min dakika (None → min_dk). Yarım/devam eden
    sezonlar hedefi kirletmesin diye ayrı eşik (BR/ARJ 2026 gürültüsü)."""
    hedef_min_dk = min_dk if hedef_min_dk is None else hedef_min_dk
    cur_pool = ps[ps["dk"] >= min_dk]
    hed_pool = ps[ps["dk"] >= hedef_min_dk]
    out: dict = {}
    for t in sorted(x for x in cur_pool["season_end"].dropna().unique()):
        cur = cur_pool[cur_pool["season_end"] == t]
        nxt = hed_pool.loc[hed_pool["season_end"] == t + 1,
                           ["player_id", "rating_dk"]].rename(
            columns={"rating_dk": "hedef"})
        m = cur.merge(nxt, on="player_id", how="inner")
        if len(m):
            out[int(t)] = m
    return out


def pearson(x, y) -> tuple[float, int]:
    """(r, n) — 20'den az eşleşmede NaN (güvenilmez)."""
    m = pd.concat([pd.Series(x).reset_index(drop=True),
                   pd.Series(y).reset_index(drop=True)], axis=1).dropna()
    if len(m) < 20:
        return float("nan"), len(m)
    return float(m.iloc[:, 0].corr(m.iloc[:, 1])), len(m)


def yetersiz(n: int, esik: int, ad: str) -> bool:
    if n < esik:
        s(f"  ~ {ad}: n={n} < {esik} — yetersiz orneklem (quick kosu olabilir)")
        return True
    return False


def load_v1(engine) -> pd.DataFrame:
    """v1 `players` tablosundan sezon rating + piyasa değerleri.

    İKİ AYRI MV kolonu (karıştırma!):
    - `mv`      : GÜNCEL piyasa değeri — yalnız GÖSTERİM için (rapor/pano).
                  Tahmin özelliği olarak kullanılırsa SIZINTI olur (2026 bilgisi).
    - `mv_hist` : Transfermarkt "1 yıl önceki değer" — sızıntısız tarihsel proxy;
                  KAPI'daki MV baseline'ı bunu kullanır (2025 özellik yılı için doğru).
    """
    q = ("SELECT sofascore_id AS player_id, season_label, MAX(rating) v1_rating, "
         "MAX(market_value_eur) mv, MAX(tm_value_1y_ago_eur) mv_hist "
         "FROM players GROUP BY sofascore_id, season_label")
    df = pd.read_sql(q, engine)
    df["season_end"] = df["season_label"].map(season_end_year)
    return df[["player_id", "season_end", "v1_rating", "mv", "mv_hist"]]
