"""Scout raporu v1.5 "Dürüst Çekirdek" — sıralama DOĞRULANMIŞ eksene dayanır.

Kalite/sıralama ekseni = **BGP** (Beklenen Gelecek Performans; WP0.2'de temporal
split ile doğrulandı: test Pearson 0.493 > ham rating 0.469 > eski Genel_adj
0.315). SIRALAMADAN İDAM EDİLENLER (WP0.1/0.2 kanıtıyla): Genel_adj ekseni,
StilUyum (gürültü), uydurma ağırlıklı Konsensus. Temalar/TM/trend YAN BİLGİ
kolonu olarak kalır — karar insanındır, skor dürüsttür.
(StilUyum P3'te player_fit.py olarak gerçek haliyle dönecek — bkz. BLUEPRINT.)

Kullanım:
    python scouting/scout_report.py --max-age 23 --max-value 25000000
    python scouting/scout_report.py --role poacher --max-age 23 --radar 5
    python scouting/scout_report.py --yerli --max-age 23 --model potential
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR, add_bgp, load_players
from composite import THEME_NAMES, add_composites, add_spos
from potential import add_potential
from roles import ROLES, role_fit
from trend import load_trend_slopes
from value_model import add_value_score
from radar import make_radar


def _find(df, name):
    hits = df[df["name"].fillna("").str.contains(name, case=False, regex=False)]
    return None if hits.empty else hits.sort_values("minutes_played", ascending=False).iloc[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--max-value", type=float, default=None)
    ap.add_argument("--position", help="Spesifik mevki filtresi (ör. ST,LW,CB)")
    ap.add_argument("--role", help="Rol (roles.py --list)")
    ap.add_argument("--yerli", action="store_true", help="Sadece Türkiye uyruklu")
    ap.add_argument("--include-fener", action="store_true", help="Fener oyuncularını da dahil et")
    ap.add_argument("--model", default="kalite",
                    choices=["kalite", "konsensus", "genel", "value", "potential", "role"],
                    help="Sıralama ekseni (kalite=BGP; konsensus/genel eski adlar, aynı eksene gider)")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--radar", type=int, default=0, help="İlk N oyuncuya radar PNG")
    ap.add_argument("--out", default=str(OUTPUT_DIR / "scout_report.xlsx"))
    args = ap.parse_args()

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    if args.role and args.role not in ROLES:
        s(f"Bilinmeyen rol: {args.role}. roles.py --list"); return

    # --- Tüm havuz (yaş sınırsız — yüzdelik tabanı) ---
    df = load_players(min_minutes=args.min_minutes)
    df = add_composites(add_spos(df))     # temalar artık YAN BİLGİ (sıralamaya girmez)
    df = add_bgp(df)                      # DOĞRULANMIŞ eksen (WP0.2: 0.493)
    slopes = load_trend_slopes()          # 3-sezon eğimi (yalnız açıklayıcı)
    if not slopes.empty:
        df = df.merge(slopes, on="sofascore_id", how="left")
    df = add_value_score(df)              # BGP-tabanlı değer
    df = add_potential(df)                # BGP-tabanlı mean-reversion + yaş

    # StilUyum İDAM EDİLDİ (WP0.1: gürültü). P3 player_fit.py gerçek ikamesi olacak.

    if args.role:
        df["RolUyum"] = role_fit(df, args.role)

    # --- Aday filtreleri ---
    c = df[df["age"].notna() & (df["age"] <= args.max_age)].copy()
    if not args.include_fener:
        c = c[~c["team_name"].fillna("").str.contains("Fenerbah")]
    if args.max_value is not None:
        c = c[c["market_value_eur"].isna() | (c["market_value_eur"] <= args.max_value)]
    if args.yerli:
        tr = c["country"].fillna("").str.contains("ürkiye", case=False) \
            | c["country"].fillna("").str.contains("urkey", case=False)
        c = c[tr]
    if args.role:
        c = c[c["spos"].isin(ROLES[args.role]["pos"])]
    elif args.position:
        wanted = {p.strip().upper() for p in args.position.split(",")}
        c = c[c["spos"].isin(wanted)]
    if c.empty:
        s("Filtrelere uyan oyuncu yok."); return

    # --- Sıralama ekseni: BGP (uydurma ağırlıklı Konsensus İDAM EDİLDİ) ---
    # Tek sahte sayı yerine: doğrulanmış BGP sıralar, diğerleri YAN YANA gösterilir.
    c["Kalite"] = c["BGP_pct"]
    sort_map = {"kalite": "Kalite", "konsensus": "Kalite", "genel": "Kalite",
                "value": "value_score", "potential": "potential", "role": "RolUyum"}
    sort_col = sort_map.get(args.model, "Kalite")
    if sort_col not in c.columns:
        sort_col = "Kalite"
    ranked = c.sort_values(sort_col, ascending=False)

    # --- Excel çıktısı ---
    mv_best = ranked["mv_best_eur"] if "mv_best_eur" in ranked.columns else ranked["market_value_eur"]
    view = pd.DataFrame({
        "Oyuncu": ranked["name"], "Yas": ranked["age"].astype("Int64"),
        "Mevki": ranked["spos"], "Kulup": ranked["team_name"],
        "Lig": ranked["tournament_name"], "LigKat": ranked["lig_katsayi"].round(2),
        "Rating": ranked["rating"].round(2),
        "BGP": ranked["BGP"].round(2),          # doğrulanmış gelecek-rating tahmini
        "Kalite": ranked["Kalite"].round(0),    # BGP mevki-içi yüzdelik (sıralama ekseni)
        **({"RolUyum": ranked["RolUyum"].round(0)} if args.role else {}),
        "Deger": ranked["value_score"].round(0),
        "Potansiyel": ranked["potential"].round(0),
        "Trend": (ranked["egim"].round(1) if "egim" in ranked.columns else ""),
        "PiyasaDegeri_M": (mv_best / 1e6).round(1),
        "SozlesmeBitis": pd.to_datetime(
            ranked.get("tm_contract_expiry"), errors="coerce").dt.date
        if "tm_contract_expiry" in ranked.columns else "",
        "Trend_%": (ranked["tm_value_trend_pct"].round(0)
                    if "tm_value_trend_pct" in ranked.columns else ""),
        "SozlesmeFirsati": (ranked["SozlesmeFirsati"].map({True: "EVET", False: ""})
                            if "SozlesmeFirsati" in ranked.columns else ""),
        **{t: ranked[t].round(0) for t in THEME_NAMES},
    })
    with pd.ExcelWriter(args.out, engine="openpyxl") as xw:
        view.to_excel(xw, sheet_name="ScoutReport", index=False)
        ws = xw.book["ScoutReport"]
        for col in ws.columns:
            w = max((len(str(cc.value)) for cc in col if cc.value is not None), default=10)
            ws.column_dimensions[col[0].column_letter].width = min(w + 2, 32)

    s(f"=== SCOUT RAPORU — sirala: {args.model} ({len(ranked)} aday) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mvv = getattr(r, "mv_best_eur", r.market_value_eur)
        mv = f"{mvv/1e6:.1f}M" if pd.notna(mvv) else "?"
        extra = f" Rol {r.RolUyum:.0f}" if args.role and pd.notna(r.RolUyum) else ""
        firsat = " *SOZ<1yil" if getattr(r, "SozlesmeFirsati", False) else ""
        tr = f" Trend {r.egim:+.0f}" if getattr(r, "egim", None) is not None and pd.notna(getattr(r, "egim", None)) else ""
        s(f"{i:2d}. Kalite {r.Kalite:.0f} (BGP {r.BGP:.2f}){extra} | {r.name} ({int(r.age)}) "
          f"{r.spos} | {r.team_name} | Deger {r.value_score:.0f} "
          f"Pot {r.potential:.0f}{tr} | {mv}{firsat}")
    s(f"\nExcel: {args.out}")

    # --- Radar PNG (ilk N) ---
    if args.radar > 0:
        made = []
        for r in ranked.head(args.radar).itertuples(index=False):
            row = _find(df, r.name)
            if row is None:
                continue
            slug = "".join(ch if ch.isalnum() else "_" for ch in r.name)[:40]
            out = OUTPUT_DIR / f"radar_{slug}.png"
            make_radar([row], out)
            made.append(out.name)
        s(f"Radar PNG ({len(made)}): " + ", ".join(made))


if __name__ == "__main__":
    main()
