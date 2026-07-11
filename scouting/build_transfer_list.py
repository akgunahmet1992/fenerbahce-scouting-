"""Fener_transfer_list.xlsx üretir — her mevki AYRI SEKME, ≤23 yaş & ≤20M€.

Havuz: age ≤ 23 + market_value ≤ 20M€ (NOT NULL) + min ≥ 600 dk + tüm ligler,
Fenerbahçe'nin kendi oyuncuları hariç. Kalite skoru (yaş bonusu YOK): mevki
içinde rating_pct*0.5 + per90_katkı_pct*0.3 + attribute_radar_pct*0.2.

Mevcut CSV/xlsx çıktılarına DOKUNMAZ; yalnızca yeni xlsx yazar.

Kullanım:
    python scouting/build_transfer_list.py
    python scouting/build_transfer_list.py --max-age 23 --max-value 20000000
"""
from __future__ import annotations
import argparse, sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402

OUT = Path(__file__).resolve().parent / "output"
POS_MAP = {"GK":"GK","G":"GK","DL":"LB","DR":"RB","DC":"CB","DM":"DM","MC":"CM",
          "ML":"LM","MR":"RM","AML":"LW","LW":"LW","AMR":"RW","RW":"RW","AMC":"AM",
          "ST":"ST","F":"ST"}
LBL = {"GK":"Kaleci","RB":"SagBek","LB":"SolBek","CB":"Stoper","DM":"OnLibero",
       "CM":"MerkezOS","AM":"OnNumara","RW":"SagKanat","LW":"SolKanat",
       "RM":"SagKanatOS","LM":"SolKanatOS","ST":"Santrafor"}
# Excel sekme sırası (Fenerbahçe ihtiyaç önceliği önce)
ORDER = ["GK","RB","LW","ST","CM","AM","LB","CB","DM","RW","RM","LM"]


def spos(d, c):
    if isinstance(d, str) and d.strip():
        f = d.split(",")[0].strip().upper()
        if f in POS_MAP: return POS_MAP[f]
    return {"G":"GK","D":"CB","M":"CM","F":"ST"}.get(c, "CM")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=23)
    ap.add_argument("--max-value", type=float, default=20_000_000)
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--out", default=str(OUT / "Fener_transfer_list.xlsx"))
    args = ap.parse_args()

    eng = get_engine()
    df = pd.read_sql(
        "SELECT name, age, position, detailed_positions, team_name, tournament_name, "
        "market_value_eur, rating, minutes_played, goals, assists, expected_goals, "
        "expected_assists, attr_attacking, attr_technical, attr_tactical, "
        "attr_defending, attr_creativity, attr_gk_saves FROM players "
        "WHERE age <= %(a)s AND minutes_played >= %(m)s AND rating IS NOT NULL "
        "AND market_value_eur IS NOT NULL AND market_value_eur <= %(v)s",
        eng, params={"a": args.max_age, "m": args.min_minutes, "v": args.max_value})
    df = df[~df["team_name"].fillna("").str.contains("Fenerbah")]
    df = df.drop_duplicates(subset=["name", "age"]).copy()
    if df.empty:
        print("Kritere uyan oyuncu yok."); return
    df["spos"] = [spos(d, c) for d, c in zip(df["detailed_positions"], df["position"])]

    contrib = (df["goals"].fillna(0)+df["assists"].fillna(0)
               +df["expected_goals"].fillna(0)+df["expected_assists"].fillna(0))
    df["per90"] = contrib / df["minutes_played"] * 90
    ac = ["attr_attacking","attr_technical","attr_tactical","attr_defending","attr_creativity"]
    df["radar"] = df[ac].mean(axis=1)
    df.loc[df["spos"]=="GK","radar"] = df.loc[df["spos"]=="GK",["attr_gk_saves","attr_tactical"]].mean(axis=1)
    g = df.groupby("spos")
    df["rp"] = g["rating"].rank(pct=True)*100
    df["pp"] = g["per90"].rank(pct=True)*100
    df["ap"] = g["radar"].rank(pct=True)*100
    hr = df["radar"].notna()
    df["KaliteSkoru"] = df["rp"]*0.5 + df["pp"]*0.3
    df.loc[hr, "KaliteSkoru"] += df.loc[hr,"ap"]*0.2
    df.loc[~hr,"KaliteSkoru"] = df.loc[~hr,"rp"]*0.62 + df.loc[~hr,"pp"]*0.38

    def view(sub):
        out = pd.DataFrame({
            "Oyuncu": sub["name"], "Yas": sub["age"].astype(int), "Mevki": sub["spos"],
            "Kulup": sub["team_name"], "Lig": sub["tournament_name"],
            "Rating": sub["rating"].round(2), "Gol": sub["goals"].fillna(0).astype(int),
            "Asist": sub["assists"].fillna(0).astype(int),
            "xG": sub["expected_goals"].round(1),
            "PiyasaDegeri_M": (sub["market_value_eur"]/1e6).round(1),
            "KaliteSkoru": sub["KaliteSkoru"].round(0).astype(int),
        })
        return out.sort_values("KaliteSkoru", ascending=False)

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(args.out, engine="openpyxl") as xw:
        # Özet sekme (hepsi)
        view(df).to_excel(xw, sheet_name="TumListe", index=False)
        # Her mevki ayrı sekme (ihtiyaç sırasıyla)
        for sp in ORDER:
            sub = df[df["spos"] == sp]
            if sub.empty: continue
            view(sub).to_excel(xw, sheet_name=LBL.get(sp, sp), index=False)
        # Sütun genişlikleri
        for ws in xw.book.worksheets:
            for col in ws.columns:
                w = max((len(str(c.value)) for c in col if c.value is not None), default=10)
                ws.column_dimensions[col[0].column_letter].width = min(w + 2, 40)

    print(f"OLUSTU: {args.out}")
    print(f"Toplam {len(df)} oyuncu, {df['spos'].nunique()} mevki sekmesi.")
    print("Mevki basina:")
    for sp in ORDER:
        n = (df["spos"] == sp).sum()
        if n: print(f"  {LBL.get(sp,sp):12}: {n}")


if __name__ == "__main__":
    main()
