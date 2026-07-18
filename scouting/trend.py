"""Trend / form modülü — oyuncunun 3 sezonluk gelişim eğimi (Blueprint Gün 7).

Elimizde 23/24, 24/25, 25/26 (ve takvim-yılı ligleri 2024/2025/2026) sezonları
var. Bu modül her oyuncunun sezon-sezon lig-düzeltilmiş kalitesini (Genel_adj)
hesaplar ve bir DOĞRUSAL EĞİM (puan/yıl) çıkarır:
    ⬆ yükselen  (eğim > +esik)   → gelişiyor
    → stabil
    ⬇ düşüşte   (eğim < -esik)   → geriliyor

ÖNEMLI: Tarihsel sezonlar --skip-squads ile çekildiğinden kimlik (yaş/mevki)
NULL'dur → `backfill_identity` ile oyuncunun güncel satırından doldurulur, sonra
`season_age` her sezon için doğru hesaplanır. Kompozit skorlar HER SEZON KENDİ
havuzunda hesaplanır (mevki-içi yüzdelik), böylece sezonlar adil kıyaslanır.

Kullanım:
    python scouting/trend.py                     # genel + yükselen/düşen listeler
    python scouting/trend.py --max-age 23        # sadece genç yükselenler
    python scouting/trend.py --min-seasons 3     # 3 sezonu tam olanlar
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import (OUTPUT_DIR, add_season_age, backfill_identity, load_players,
                    season_end_year)
from composite import add_composites, add_spos

RISE = 3.0   # eğim eşiği (Genel_adj puan / yıl): üstü ⬆, altı(-) ⬇


def season_composites(min_minutes: int = 600) -> pd.DataFrame:
    """Oyuncu-sezon tablosu: her satır bir (oyuncu, yıl) + o sezonun KENDİ
    havuzunda hesaplanmış Genel_adj (+ tema/kimlik kolonları). Hem compute_trend
    hem backtest bunu kullanır (tek gerçek kaynak)."""
    df = load_players(season="all", min_minutes=min_minutes)
    df = backfill_identity(df)                       # tarihsel kimliği doldur
    df = add_season_age(df)                           # sezona-göre doğru yaş
    df["yr"] = df["season_label"].map(season_end_year)
    df = df[df["yr"].notna()]
    # oyuncu-sezon: en çok dakikalı satır (aynı sezon birden çok lig olabilir)
    df = df.sort_values("minutes_played", ascending=False).drop_duplicates(
        ["sofascore_id", "yr"])
    # Her sezonu KENDİ havuzunda kompozitle (mevki-içi yüzdelik adil olsun)
    parts = [add_composites(add_spos(grp)) for _, grp in df.groupby("yr")]
    return pd.concat(parts, ignore_index=True)


def compute_trend(min_minutes: int = 600, min_seasons: int = 2) -> pd.DataFrame:
    """Her oyuncu için sezon-sezon Genel_adj + doğrusal eğim döndürür."""
    df = season_composites(min_minutes)

    # Oyuncu başına eğim (Genel_adj ~ yıl doğrusal regresyon)
    rows = []
    for sid, g in df.groupby("sofascore_id"):
        g = g.dropna(subset=["Genel_adj", "yr"]).sort_values("yr")
        if g["yr"].nunique() < min_seasons:
            continue
        years = g["yr"].to_numpy(float)
        vals = g["Genel_adj"].to_numpy(float)
        slope = float(np.polyfit(years - years.min(), vals, 1)[0])  # puan/yıl
        last = g.iloc[-1]
        rows.append({
            "sofascore_id": sid, "name": last["name"], "spos": last["spos"],
            "team_name": last["team_name"], "tournament_name": last["tournament_name"],
            "age": last.get("age"),
            "sezon_sayisi": int(g["yr"].nunique()),
            "genel_ilk": round(vals[0], 0), "genel_son": round(vals[-1], 0),
            "egim": round(slope, 1),
            "seri": " → ".join(f"{int(y)}:{v:.0f}" for y, v in zip(years, vals)),
        })
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    out["trend"] = np.where(out["egim"] >= RISE, "YUKSELIS",
                    np.where(out["egim"] <= -RISE, "DUSUS", "STABIL"))
    return out.sort_values("egim", ascending=False)


def load_trend_slopes(min_minutes: int = 600, min_seasons: int = 2) -> pd.DataFrame:
    """Diğer modeller (potential, scout_report) için ince trend tablosu:
    [sofascore_id, egim, trend]. Varsa hazır `trend.csv`'den okur (hızlı),
    yoksa hesaplar. Böylece pipeline'da tek kez hesaplanır."""
    p = OUTPUT_DIR / "trend.csv"
    if p.exists():
        try:
            d = pd.read_csv(p)
            if {"sofascore_id", "egim"}.issubset(d.columns):
                d = d[["sofascore_id", "egim", "trend"]].copy()
                d["sofascore_id"] = pd.to_numeric(d["sofascore_id"], errors="coerce")
                return d.dropna(subset=["sofascore_id"])
        except Exception:  # noqa: BLE001
            pass
    t = compute_trend(min_minutes, min_seasons)
    return (t[["sofascore_id", "egim", "trend"]] if not t.empty
            else pd.DataFrame(columns=["sofascore_id", "egim", "trend"]))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--min-seasons", type=int, default=2)
    ap.add_argument("--max-age", type=int, default=None, help="Sadece bu yaşa kadar")
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    tr = compute_trend(args.min_minutes, args.min_seasons)
    if tr.empty:
        s("Trend hesaplanacak yeterli cok-sezon verisi yok."); return
    # trend.csv HER ZAMAN tam set (diğer modeller cache olarak okur); ekranda filtreli
    tr.to_csv(OUTPUT_DIR / "trend.csv", index=False, encoding="utf-8-sig")
    s(f"CSV: {OUTPUT_DIR / 'trend.csv'} ({len(tr)} oyuncu, >= {args.min_seasons} sezon)")
    if args.max_age is not None:
        tr = tr[tr["age"].notna() & (tr["age"] <= args.max_age)]

    def show(title, sub):
        s(f"\n=== {title} ===")
        for r in sub.head(args.top).itertuples(index=False):
            ok = "?" if pd.isna(r.age) else int(r.age)
            s(f"  {r.egim:+.1f}/yil | {r.name} ({ok}) {r.spos} | {r.team_name} "
              f"| {r.seri}")

    yuksel = tr[tr["trend"] == "YUKSELIS"].sort_values("egim", ascending=False)
    dusus = tr[tr["trend"] == "DUSUS"].sort_values("egim")
    yas_not = f" (<= {args.max_age} yas)" if args.max_age else ""
    show(f"EN COK YUKSELEN{yas_not}", yuksel)
    show(f"EN COK DUSUSTE{yas_not}", dusus)
    s(f"\nOzet: {len(yuksel)} yukselis, {len(dusus)} dusus, "
      f"{(tr['trend']=='STABIL').sum()} stabil.")


if __name__ == "__main__":
    main()
