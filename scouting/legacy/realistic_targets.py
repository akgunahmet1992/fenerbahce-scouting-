"""Fenerbahçe için GERÇEKÇİ (≤25M) U23 transfer hedefleri — DETAYLI mevki
(sol bek/sağ bek dahil). 3 model konsensüsünü detailed_positions + market_value
ile birleştirir, Fenerbahçe'nin spesifik mevki ihtiyacına göre sıralar.

Kullanım: python scouting/realistic_targets.py
"""
from __future__ import annotations
import sys, os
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

BUDGET = 25_000_000  # ≤25M EUR gerçekçi bant
OUT = Path(__file__).resolve().parent / "output"

# Sofascore detailed pozisyon kodu -> spesifik mevki (ilk kod baz alınır)
POS_MAP = {
    "GK": "GK", "G": "GK",
    "DL": "LB", "DR": "RB", "DC": "CB",
    "DM": "DM", "MC": "CM",
    "ML": "LM", "MR": "RM",
    "AML": "LW", "LW": "LW", "AMR": "RW", "RW": "RW", "AMC": "AM",
    "ST": "ST", "F": "ST",
}
POS_LABEL = {"GK":"Kaleci","LB":"Sol Bek","RB":"Sağ Bek","CB":"Stoper","DM":"Ön Libero",
             "CM":"Merkez OS","LM":"Sol Kanat(OS)","RM":"Sağ Kanat(OS)","LW":"Sol Kanat",
             "RW":"Sağ Kanat","AM":"10 Numara","ST":"Santrfor"}


def specific_pos(detailed, coarse):
    if isinstance(detailed, str) and detailed.strip():
        first = detailed.split(",")[0].strip().upper()
        if first in POS_MAP:
            return POS_MAP[first]
    return {"G":"GK","D":"CB","M":"CM","F":"ST"}.get(coarse)  # fallback


def main():
    eng = get_engine()
    # Tüm oyuncuları (kimlik + detailed_pos + market_value) çek
    db = pd.read_sql("SELECT name, age, position, detailed_positions, team_name, "
                     "tournament_name, market_value_eur, rating, minutes_played "
                     "FROM players WHERE minutes_played>=450", eng)
    db["spos"] = [specific_pos(d, c) for d, c in zip(db["detailed_positions"], db["position"])]

    # 3 model skorlarını oku ve join et (name+age)
    def load(f, col):
        d = pd.read_csv(OUT / f); d.columns = [c.lower().strip() for c in d.columns]
        return d[["name", "age", col]].rename(columns={col: col})
    r = load("model_radar_u23.csv", "radar_score")
    p = load("model_performance_u23.csv", "perf_score")
    v = load("model_value_u23.csv", "value_score")
    m = db.merge(r, on=["name","age"]).merge(p, on=["name","age"]).merge(v, on=["name","age"])
    m = m.drop_duplicates(subset=["name","age","spos"])

    # Spesifik mevki içinde 0-100 yüzdelik + konsensüs
    for col, new in [("radar_score","r"),("perf_score","p"),("value_score","v")]:
        m[new] = m.groupby("spos")[col].rank(pct=True) * 100
    m["consensus"] = m[["r","p","v"]].mean(axis=1)
    m["agree"] = (m[["r","p","v"]] >= 70).sum(axis=1)

    # ≤25M bütçe (market_value NULL = bilinmiyor, dahil et ama işaretle)
    real = m[(m["market_value_eur"].isna()) | (m["market_value_eur"] <= BUDGET)].copy()

    # Fenerbahçe kadrosu spesifik mevki analizi (ihtiyaç)
    fb = db[db["team_name"].str.contains("Fenerbah", na=False)].copy()
    print("=== FENERBAHÇE KADROSU (spesifik mevki) ===")
    need_order = []
    for sp in ["GK","RB","LB","CB","DM","CM","AM","RW","LW","RM","LM","ST"]:
        grp = fb[fb["spos"] == sp]
        if len(grp) == 0:
            need_order.append((sp, 99, 0, 0)); continue
        avg_age = grp["age"].mean(); avg_r = grp["rating"].mean(); n = len(grp)
        # ihtiyaç skoru: yaşlı + az sayı + düşük rating = yüksek ihtiyaç
        need = (avg_age - 24) * 3 + (2 - n) * 5 + (7.0 - (avg_r or 7)) * 10
        need_order.append((sp, avg_age, n, need))
        print(f"  {POS_LABEL.get(sp,sp):14} sayı={n} yaş_ort={avg_age:.1f} rating={avg_r:.2f} ihtiyaç={need:.0f}".encode('ascii','replace').decode('ascii'))

    need_order.sort(key=lambda x: -x[3])
    print("\n=== GERÇEKÇİ HEDEFLER (≤25M, U23) — spesifik mevkiye göre ===")
    rows_out = []
    for sp, avg_age, n, need in need_order:
        sub = real[real["spos"] == sp].sort_values("consensus", ascending=False).head(5)
        if sub.empty: continue
        tag = "🔴İHTİYAÇ" if need >= 15 else ("🟠" if need >= 5 else "🟢")
        print(f"\n### {POS_LABEL.get(sp,sp)} [{sp}] {tag} (Fener yaş_ort {avg_age:.0f}, n={n})")
        for _, x in sub.iterrows():
            mv = f"{x['market_value_eur']/1e6:.0f}M" if pd.notna(x['market_value_eur']) else "?"
            print(f"  {x['name']} ({int(x['age'])}) {x['team_name']} [{x['tournament_name']}] "
                  f"| konsensüs {x['consensus']:.0f} | {x['agree']}/3 | rating {x['rating']:.2f} | {mv}"
                  .encode('ascii','replace').decode('ascii'))
            rows_out.append({"spos":sp,"pos_label":POS_LABEL.get(sp,sp),"need":round(need),
                             "name":x["name"],"age":int(x["age"]),"team":x["team_name"],
                             "league":x["tournament_name"],"consensus":round(x["consensus"]),
                             "agree":int(x["agree"]),"rating":round(x["rating"],2),
                             "market_value_eur":x["market_value_eur"]})
    pd.DataFrame(rows_out).to_csv(OUT/"realistic_targets.csv", index=False, encoding="utf-8-sig")
    print(f"\nCSV: {OUT/'realistic_targets.csv'}")


if __name__ == "__main__":
    main()
