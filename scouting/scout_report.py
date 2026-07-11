"""Scout raporu — tüm modelleri tek tabloda birleştiren sürücü.

composite (tema skorları) üstüne şu modelleri kolon olarak ekler ve tek Excel'de
yan yana sunar:
  Genel (kompozit), RolUyum (--role verilirse), Deger (Moneyball), Potansiyel
  (yaş-projeksiyon), StilUyum (Fenerbahçe centroid), Konsensus (bunların ort.).
Filtreler: yaş, değer tavanı, mevki, rol, yerli, Fener-hariç. Kısa listeye radar
PNG üretir. (Benzer-oyuncu arama ayrı: scouting/similarity.py)

Kullanım:
    python scouting/scout_report.py --max-age 23 --max-value 25000000
    python scouting/scout_report.py --role poacher --max-age 23 --radar 5
    python scouting/scout_report.py --yerli --max-age 23 --model potential
"""
from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from common import OUTPUT_DIR, load_players
from composite import THEME_NAMES, add_composites, add_spos
from potential import add_potential
from roles import ROLES, role_fit
from style_fit import _cos, _vec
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
    ap.add_argument("--model", default="konsensus",
                    choices=["konsensus", "genel", "value", "potential", "style", "role"],
                    help="Sıralama modeli")
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--radar", type=int, default=0, help="İlk N oyuncuya radar PNG")
    ap.add_argument("--out", default=str(OUTPUT_DIR / "scout_report.xlsx"))
    args = ap.parse_args()

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    if args.role and args.role not in ROLES:
        s(f"Bilinmeyen rol: {args.role}. roles.py --list"); return

    # --- Tüm havuz: percentile + centroid tabanı (yaş sınırsız) ---
    df = load_players(min_minutes=args.min_minutes)
    df = add_composites(add_spos(df))
    df = add_value_score(df)
    df = add_potential(df)

    # StilUyum: Fener kadro centroid'i (mevki başına), adaya kosinüs
    fener = df[df["team_name"].fillna("").str.contains("Fenerbah")]
    if not fener.empty:
        centroids = fener.groupby("spos")[THEME_NAMES].mean()
        overall = np.nan_to_num(fener[THEME_NAMES].mean().to_numpy(float), nan=50.0)
        def cfor(sp):
            if sp in centroids.index:
                v = centroids.loc[sp].to_numpy(float)
                if not np.isnan(v).all():
                    return np.nan_to_num(v, nan=50.0)
            return overall
        df["StilUyum"] = [ _cos(_vec(r), cfor(r["spos"])) * 100 for _, r in df.iterrows() ]
    else:
        df["StilUyum"] = np.nan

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

    # --- Konsensus (mevcut model kolonlarının ortalaması) ---
    model_cols = ["Genel", "value_score", "potential", "StilUyum"]
    if args.role:
        model_cols.append("RolUyum")
    c["Konsensus"] = c[[m for m in model_cols if m in c.columns]].mean(axis=1, skipna=True)

    sort_map = {"konsensus": "Konsensus", "genel": "Genel", "value": "value_score",
                "potential": "potential", "style": "StilUyum", "role": "RolUyum"}
    sort_col = sort_map[args.model]
    if sort_col not in c.columns:
        sort_col = "Konsensus"
    ranked = c.sort_values(sort_col, ascending=False)

    # --- Excel çıktısı ---
    view = pd.DataFrame({
        "Oyuncu": ranked["name"], "Yas": ranked["age"].astype("Int64"),
        "Mevki": ranked["spos"], "Kulup": ranked["team_name"],
        "Lig": ranked["tournament_name"], "Rating": ranked["rating"].round(2),
        "Genel": ranked["Genel"].round(0),
        **({"RolUyum": ranked["RolUyum"].round(0)} if args.role else {}),
        "Deger": ranked["value_score"].round(0),
        "Potansiyel": ranked["potential"].round(0),
        "StilUyum": ranked["StilUyum"].round(0),
        "Konsensus": ranked["Konsensus"].round(0),
        "PiyasaDegeri_M": (ranked["market_value_eur"] / 1e6).round(1),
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
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        extra = f" Rol {r.RolUyum:.0f}" if args.role and pd.notna(r.RolUyum) else ""
        s(f"{i:2d}. Kons {r.Konsensus:.0f}{extra} | {r.name} ({int(r.age)}) {r.spos} | "
          f"{r.team_name} | Genel {r.Genel:.0f} Deger {r.value_score:.0f} "
          f"Pot {r.potential:.0f} Stil {r.StilUyum:.0f} | {mv}")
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
