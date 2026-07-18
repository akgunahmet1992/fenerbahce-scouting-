"""Fenerbahçe 50M€ transfer paketi kurucu (wonderkid DEĞİL — saf kalite).

Havuz: age ≤ --max-age (26) + market_value ≤ --max-per-player (35M) + min≥900 dk.
Skor (YAŞ BONUSU YOK): mevki içinde rating_pct*0.5 + per90_pct*0.3 +
attr_radar_pct*0.2 (attribute varsa; yoksa rating+per90 yeniden ağırlıklı).
Fenerbahçe ihtiyaç mevkilerine (kaleci/sağ bek kritik) shortlist kotası.
Bütçe paketi: toplam ≤ --budget (50M), ≥ --min-signings (3), ihtiyaç
mevkilerini (GK + RB + hücum) kapsayan, değer-verimliliği yüksek optimal seçim.

Kullanım: python scouting/squad_builder.py
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# --- legacy/ klasorunden calisabilmek icin path ayari (otomatik eklendi) ---
import sys as _s
from pathlib import Path as _P
_s.path.insert(0, str(_P(__file__).resolve().parent.parent))         # scouting/
_s.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))  # proje koku
# --------------------------------------------------------------------------
from db import get_engine  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"
POS_MAP = {"GK":"GK","G":"GK","DL":"LB","DR":"RB","DC":"CB","DM":"DM","MC":"CM",
          "ML":"LM","MR":"RM","AML":"LW","LW":"LW","AMR":"RW","RW":"RW","AMC":"AM",
          "ST":"ST","F":"ST"}
LBL = {"GK":"Kaleci","LB":"Sol Bek","RB":"Sağ Bek","CB":"Stoper","DM":"Ön Libero",
       "CM":"Merkez OS","LM":"Sol Kanat(OS)","RM":"Sağ Kanat(OS)","LW":"Sol Kanat",
       "RW":"Sağ Kanat","AM":"10 Numara","ST":"Santrfor"}
# Fenerbahçe ihtiyaç önceliği (needs analizinden): kritik mevkiler
NEED = {"GK":3.0, "RB":3.0, "LW":1.6, "ST":1.3, "CM":1.2, "AM":1.2,
        "LB":1.0, "CB":1.0, "DM":1.0, "RW":1.0, "RM":1.0, "LM":1.0}


def spos(d, c):
    if isinstance(d, str) and d.strip():
        f = d.split(",")[0].strip().upper()
        if f in POS_MAP: return POS_MAP[f]
    return {"G":"GK","D":"CB","M":"CM","F":"ST"}.get(c, "CM")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=26)
    ap.add_argument("--max-per-player", type=float, default=35_000_000)
    ap.add_argument("--budget", type=float, default=50_000_000)
    ap.add_argument("--min-minutes", type=int, default=900)
    ap.add_argument("--min-signings", type=int, default=3)
    ap.add_argument("--shortlist", type=int, default=50)
    args = ap.parse_args()

    eng = get_engine()
    df = pd.read_sql(
        "SELECT name, age, position, detailed_positions, team_name, tournament_name, "
        "market_value_eur, rating, minutes_played, goals, assists, expected_goals, "
        "expected_assists, attr_attacking, attr_technical, attr_tactical, "
        "attr_defending, attr_creativity, attr_gk_saves FROM players "
        "WHERE age <= %(a)s AND minutes_played >= %(m)s AND rating IS NOT NULL "
        "AND market_value_eur IS NOT NULL AND market_value_eur <= %(v)s",
        eng, params={"a": args.max_age, "m": args.min_minutes, "v": args.max_per_player})
    df = df[~df["team_name"].fillna("").str.contains("Fenerbah")]  # Fener'in kendi oyuncusu değil
    df = df.drop_duplicates(subset=["name", "age"]).copy()
    df["spos"] = [spos(d, c) for d, c in zip(df["detailed_positions"], df["position"])]

    contrib = (df["goals"].fillna(0)+df["assists"].fillna(0)
               +df["expected_goals"].fillna(0)+df["expected_assists"].fillna(0))
    df["per90"] = contrib / df["minutes_played"] * 90
    # attribute radar ortalaması (saha: 5 attr; kaleci: gk_saves + tactical)
    attr_cols = ["attr_attacking","attr_technical","attr_tactical","attr_defending","attr_creativity"]
    df["radar"] = df[attr_cols].mean(axis=1)
    df.loc[df["spos"]=="GK","radar"] = df.loc[df["spos"]=="GK", ["attr_gk_saves","attr_tactical"]].mean(axis=1)

    g = df.groupby("spos")
    df["rating_pct"] = g["rating"].rank(pct=True)*100
    df["per90_pct"] = g["per90"].rank(pct=True)*100
    df["radar_pct"] = g["radar"].rank(pct=True)*100
    has_r = df["radar"].notna()
    df["quality"] = df["rating_pct"]*0.5 + df["per90_pct"]*0.3
    df.loc[has_r, "quality"] += df.loc[has_r, "radar_pct"]*0.2
    df.loc[~has_r, "quality"] = df.loc[~has_r,"rating_pct"]*0.62 + df.loc[~has_r,"per90_pct"]*0.38
    # ihtiyaç ağırlıklı skor (shortlist sıralaması için) + değer verimliliği
    df["need_score"] = df["quality"] * df["spos"].map(NEED).fillna(1.0)
    df["vfm"] = df["quality"] / (df["market_value_eur"]/1e6 + 3)  # skor / (M€ + tampon)

    # === 50 ADAYLIK SHORTLIST: ihtiyaç mevkilerine kota ===
    shortlist = df.sort_values("need_score", ascending=False).head(args.shortlist)
    print(f"=== 50 ADAY (≤{args.max_age} yaş, ≤{args.max_per_player/1e6:.0f}M€, min≥{args.min_minutes}dk) ===")
    for sp in sorted(shortlist["spos"].unique(), key=lambda s:-NEED.get(s,1)):
        sub = shortlist[shortlist["spos"]==sp].sort_values("quality", ascending=False)
        star = "🔴" if NEED.get(sp,1)>=3 else ("🟠" if NEED.get(sp,1)>=1.5 else "")
        print(f"\n-- {LBL.get(sp,sp)} [{sp}] {star} --")
        for _,x in sub.iterrows():
            print(f"  {x['quality']:.0f} | {x['name']} ({int(x['age'])}) {x['team_name']} "
                  f"[{x['tournament_name']}] | rating {x['rating']:.2f} | "
                  f"{x['market_value_eur']/1e6:.0f}M€".encode('ascii','replace').decode('ascii'))
    shortlist.to_csv(OUT/"squad_50m_shortlist.csv", index=False, encoding="utf-8-sig")

    # === 50M PAKET: greedy value-for-money, ihtiyaç mevkilerini kapsa ===
    def build_package(pool, budget, min_sign, must_cover):
        pick, spent, covered = [], 0.0, set()
        # 1) Zorunlu mevkiler (kaleci + sağ bek + bir hücum) — her birinden en iyi vfm, bütçeye sığan
        for grp in must_cover:
            cand = pool[pool["spos"].isin(grp) & ~pool["name"].isin([p["name"] for p in pick])]
            cand = cand[cand["market_value_eur"] <= (budget-spent)].sort_values("quality", ascending=False)
            if not cand.empty:
                x = cand.iloc[0]; pick.append(x); spent += x["market_value_eur"]; covered.add(x["spos"])
        # 2) Kalan bütçeyle en yüksek kaliteli (vfm) ekle, ≥min_sign olana dek + bütçe bitene dek
        rest = pool[~pool["name"].isin([p["name"] for p in pick])].sort_values("quality", ascending=False)
        for _,x in rest.iterrows():
            if spent + x["market_value_eur"] <= budget:
                pick.append(x); spent += x["market_value_eur"]
            if len(pick) >= max(min_sign,4) and spent > budget*0.9:
                break
        return pick, spent

    must = [["GK"], ["RB"], ["LW","ST","AM","RW"]]  # kaleci + sağ bek + bir hücum
    pkg, total = build_package(df, args.budget, args.min_signings, must)
    print(f"\n\n=== ÖNERİLEN 50M€ PAKET ({len(pkg)} oyuncu, toplam {total/1e6:.1f}M€) ===")
    for x in sorted(pkg, key=lambda r:-r["market_value_eur"]):
        print(f"  {LBL.get(x['spos'],x['spos']):12} | {x['name']} ({int(x['age'])}) "
              f"{x['team_name']} | rating {x['rating']:.2f} | kalite {x['quality']:.0f} | "
              f"{x['market_value_eur']/1e6:.0f}M€".encode('ascii','replace').decode('ascii'))
    print(f"  {'':12}   TOPLAM: {total/1e6:.1f}M€ / {args.budget/1e6:.0f}M€  ({len(pkg)} transfer)")
    pd.DataFrame(pkg)[["name","age","spos","team_name","tournament_name","rating",
                       "quality","market_value_eur"]].to_csv(
        OUT/"squad_50m_package.csv", index=False, encoding="utf-8-sig")
    print(f"\nCSV: squad_50m_shortlist.csv (50 aday) + squad_50m_package.csv (paket)")


if __name__ == "__main__":
    main()
