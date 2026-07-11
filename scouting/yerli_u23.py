"""Yerli (Türk) U23 çoklu-model tarama — Süper Lig yabancı kotası odaklı.

Kullanıcı isteği: "modelleri anlatan, 23 yaş altı, YERLİ SINIRINI dahil ettiğimiz
birkaç model oluşturalım ve en iyi oyuncuları bulalım." Süper Lig'de yabancı
sınırı olduğu için yerli oyuncular stratejik değerli → SADECE yerli liste.

3 model (hepsi mevki içinde 0-100 yüzdelik):
  P (Performans): rating + per90 hücum katkısı + mevkiye-özel rol statı.
  R (Radar):      Sofascore attribute beşgeni (saha: 5 attr; kaleci: gk seti).
  V (Değer):      temel kalite / piyasa değeri (ucuz+iyi yerli öne çıkar).
  Konsensüs:      üç modelin ortalaması; uyum = kaç model ≥70.

KRİTİK: Yüzdelikler TÜM U23 havuzuna (tüm uyruklar) göre hesaplanır, çıktı ise
country='Türkiye' ile filtrelenir → skor "bu mevkideki tüm U23'ler arasında ne
kadar iyi" anlamına gelir (23 kişilik yerli havuz kendi içinde çok küçük).

Mevcut CSV/xlsx çıktılarına DOKUNMAZ; yalnızca yeni dosya yazar.

Kullanım:
    python scouting/yerli_u23.py
    python scouting/yerli_u23.py --max-age 23 --min-minutes 600
"""
from __future__ import annotations
import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import load_players, pct, per90, OUTPUT_DIR  # noqa: E402

# detailed_positions ilk kodu -> spesifik mevki
POS_MAP = {"GK":"GK","G":"GK","DL":"LB","DR":"RB","DC":"CB","DM":"DM","MC":"CM",
           "ML":"LM","MR":"RM","AML":"LW","LW":"LW","AMR":"RW","RW":"RW",
           "AMC":"AM","ST":"ST","F":"ST"}
LBL = {"GK":"Kaleci","RB":"SagBek","LB":"SolBek","CB":"Stoper","DM":"OnLibero",
       "CM":"MerkezOS","AM":"OnNumara","RW":"SagKanat","LW":"SolKanat",
       "RM":"SagKanatOS","LM":"SolKanatOS","ST":"Santrafor"}
ORDER = ["GK","RB","LW","ST","CM","AM","LB","CB","DM","RW","RM","LM"]

# Mevkiye-özel rol statları (per90 toplamı; mevki içinde yüzdelenir)
DEF_POS = {"CB", "LB", "RB", "DM"}
MID_POS = {"CM"}
ATT_POS = {"AM", "LW", "RW", "LM", "RM"}


def spos(d, c):
    if isinstance(d, str) and d.strip():
        f = d.split(",")[0].strip().upper()
        if f in POS_MAP:
            return POS_MAP[f]
    return {"G":"GK","D":"CB","M":"CM","F":"ST"}.get(c, "CM")


def role_metric(df: pd.DataFrame) -> pd.Series:
    """Her oyuncu için mevkiye-özel rol statı (per90 ham; yüzdelik sonra)."""
    def p90(col):
        return per90(df, col).fillna(0)
    gk   = p90("goals_prevented") + p90("saves") * 0.1
    dfn  = p90("tackles") + p90("interceptions") + p90("clearances") + p90("aerial_duels_won")
    mid  = p90("key_passes") + p90("successful_dribbles") + p90("tackles") + p90("interceptions")
    att  = p90("key_passes") + p90("big_chances_created") + p90("successful_dribbles")
    st   = p90("goals") + df["expected_goals"].fillna(0) / df["minutes_played"] * 90 + p90("shots_on_target")
    out = pd.Series(0.0, index=df.index)
    sp = df["spos"]
    out[sp == "GK"] = gk[sp == "GK"]
    out[sp.isin(DEF_POS)] = dfn[sp.isin(DEF_POS)]
    out[sp.isin(MID_POS)] = mid[sp.isin(MID_POS)]
    out[sp.isin(ATT_POS)] = att[sp.isin(ATT_POS)]
    out[sp == "ST"] = st[sp == "ST"]
    return out


def gpct(df, col):
    """Spesifik mevki (spos) içinde 0-100 yüzdelik."""
    return df.groupby("spos")[col].transform(pct)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-age", type=int, default=23)
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-value", type=float, default=25_000_000,
                    help="Gerçekçilik tavanı (EUR); üstü ele (Arda Güler vb.)")
    ap.add_argument("--out", default=str(OUTPUT_DIR / "yerli_u23.xlsx"))
    ap.add_argument("--md", default=str(OUTPUT_DIR / "yerli_u23.md"))
    args = ap.parse_args()

    # TAM U23 havuzu (tüm uyruklar) — yüzdelik tabanı
    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    if df.empty:
        print("U23 havuzu bos."); return
    df["spos"] = [spos(d, c) for d, c in zip(df["detailed_positions"], df["position"])]

    # --- Ortak parçalar ---
    contrib = pd.Series(0.0, index=df.index)
    for col in ["expected_goals", "expected_assists", "goals", "assists"]:
        contrib = contrib + per90(df, col).fillna(0)
    df["contrib90"] = contrib
    df["role_stat"] = role_metric(df)
    field_attrs = ["attr_attacking", "attr_technical", "attr_tactical",
                   "attr_defending", "attr_creativity"]
    df["radar_raw"] = df[field_attrs].mean(axis=1)
    gk_mask = df["spos"] == "GK"
    df.loc[gk_mask, "radar_raw"] = df.loc[gk_mask, ["attr_gk_saves", "attr_tactical"]].mean(axis=1)

    # --- Mevki içi yüzdelikler (TAM U23 havuzuna göre) ---
    df["rating_pct"] = gpct(df, "rating")
    df["contrib_pct"] = gpct(df, "contrib90")
    df["role_pct"] = gpct(df, "role_stat")
    df["radar_pct"] = gpct(df, "radar_raw")

    # --- Model P (Performans) ---
    df["P"] = df["rating_pct"] * 0.5 + df["contrib_pct"] * 0.3 + df["role_pct"] * 0.2

    # --- Model R (Radar) — attribute'u olmayan NULL ---
    df["R"] = df["radar_pct"]

    # --- Model V (Değer) — temel kalite / piyasa değeri, gençlik hafif ayarlı ---
    base_quality = df["rating_pct"] * 0.6 + df["contrib_pct"] * 0.4
    has_mv = df["market_value_eur"].notna() & (df["market_value_eur"] > 0)
    mv_pct = pd.Series(float("nan"), index=df.index, dtype="float64")
    mv_pct[has_mv] = df[has_mv].groupby("spos")["market_value_eur"].transform(pct)
    age_bonus = 1 + (args.max_age - df["age"]) * 0.04
    df["v_raw"] = base_quality * age_bonus / (mv_pct + 25)    # NULL mv -> NaN
    df["V"] = df.groupby("spos")["v_raw"].transform(pct)      # mevki içi yüzdelik

    # --- Konsensüs (mevcut model yüzdeliklerinin ortalaması) ---
    models = df[["P", "R", "V"]]
    df["Konsensus"] = models.mean(axis=1, skipna=True)
    df["Uyum"] = (models >= 70).sum(axis=1)

    # === SADECE YERLİ (country = Türkiye) + GERÇEKÇİ (≤max-value) + Fener hariç ===
    is_tr = (df["country"].fillna("").str.contains("ürkiye", case=False)
             | df["country"].fillna("").str.contains("urkey", case=False))
    realistic = df["market_value_eur"].isna() | (df["market_value_eur"] <= args.max_value)
    not_fener = ~df["team_name"].fillna("").str.contains("Fenerbah")
    yer = df[is_tr & realistic & not_fener].copy()
    if yer.empty:
        print("Kritere uyan yerli (Turkiye) U23 oyuncu bulunamadi."); return

    def view(sub):
        return pd.DataFrame({
            "Oyuncu": sub["name"],
            "Yas": sub["age"].astype("Int64"),
            "Mevki": sub["spos"].map(LBL).fillna(sub["spos"]),
            "Kulup": sub["team_name"],
            "Lig": sub["tournament_name"],
            "Rating": sub["rating"].round(2),
            "P": sub["P"].round(0).astype("Int64"),
            "R": sub["R"].round(0).astype("Int64"),
            "V": sub["V"].round(0).astype("Int64"),
            "Konsensus": sub["Konsensus"].round(0).astype("Int64"),
            "Uyum": sub["Uyum"].astype("Int64"),
            "PiyasaDegeri_M": (sub["market_value_eur"] / 1e6).round(1),
        })

    # --- Excel: konsensüs + her model + mevki özet ---
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    with pd.ExcelWriter(args.out, engine="openpyxl") as xw:
        view(yer.sort_values("Konsensus", ascending=False)).to_excel(
            xw, sheet_name="Konsensus", index=False)
        view(yer.sort_values("P", ascending=False)).to_excel(
            xw, sheet_name="Performans", index=False)
        view(yer.sort_values("R", ascending=False, na_position="last")).to_excel(
            xw, sheet_name="Radar", index=False)
        view(yer.sort_values("V", ascending=False, na_position="last")).to_excel(
            xw, sheet_name="Deger", index=False)
        for sp in ORDER:
            sub = yer[yer["spos"] == sp]
            if sub.empty:
                continue
            view(sub.sort_values("Konsensus", ascending=False)).to_excel(
                xw, sheet_name=LBL.get(sp, sp), index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                w = max((len(str(c.value)) for c in col if c.value is not None), default=10)
                ws.column_dimensions[col[0].column_letter].width = min(w + 2, 40)

    # --- Markdown rapor (modelleri anlatır) ---
    write_report(args.md, yer)

    # --- Konsol ---
    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    s("=== MODELLER ===")
    s("  P (Performans) : rating(%50) + per90 hucum katki(%30) + mevki rol stat(%20)")
    s("  R (Radar)      : Sofascore attribute besgeni (mevki ici yuzdelik)")
    s("  V (Deger)      : temel kalite / piyasa degeri (ucuz+iyi one cikar)")
    s("  Konsensus      : uc modelin ortalamasi | Uyum = kac model >=70")
    s("  * Yuzdelikler TUM U23 havuzuna gore; liste yalnizca YERLI (Turkiye).")
    s(f"  * Gercekci hedef: <= {args.max_value/1e6:.0f}M EUR, Fenerbahce HARIC.\n")

    s(f"=== YERLI U23 GERCEKCI HEDEFLER — KONSENSUS ({len(yer)} oyuncu) ===")
    top = yer.sort_values("Konsensus", ascending=False)
    for i, r in enumerate(top.itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        R = f"{r.R:.0f}" if pd.notna(r.R) else "-"
        V = f"{r.V:.0f}" if pd.notna(r.V) else "-"
        s(f"{i:2d}. {r.name} ({int(r.age)}) {LBL.get(r.spos, r.spos)} | "
          f"{r.team_name} [{r.tournament_name}] | Kons {r.Konsensus:.0f} "
          f"(P{r.P:.0f} R{R} V{V}) | rating {r.rating:.2f} | {mv}")

    s("\n=== MEVKI BASINA EN IYI YERLI U23 (gercekci) ===")
    for sp in ORDER:
        sub = yer[yer["spos"] == sp].sort_values("Konsensus", ascending=False)
        if sub.empty:
            continue
        s(f"\n-- {LBL.get(sp, sp)} --")
        for r in sub.head(3).itertuples(index=False):
            s(f"   {r.Konsensus:.0f} | {r.name} ({int(r.age)}) {r.team_name} "
              f"[{r.tournament_name}] | rating {r.rating:.2f}")

    s(f"\nExcel: {args.out}")
    s(f"Rapor: {args.md}")


def write_report(path, yer):
    lines = [
        "# Yerli U23 Çoklu-Model Tarama (Süper Lig yabancı kotası odaklı)\n",
        "Süper Lig'de yabancı sınırı olduğu için **yerli (Türk) oyuncular** "
        "kadro planlamasında stratejik değer taşır. Bu rapor 23 yaş altı Türk "
        "oyuncuları üç farklı modelle değerlendirir. Skorlar 0-100 yüzdeliktir "
        "ve oyuncunun **kendi mevkisindeki tüm U23'ler (tüm uyruklar)** "
        "arasındaki yerini gösterir — yani 90 = o mevkideki U23'lerin %90'ından "
        "iyi.\n",
        "## Modeller\n",
        "- **P — Performans:** Sofascore rating (%50) + 90 dk başına hücum "
        "katkısı xG+xA+gol+asist (%30) + mevkiye özel rol statı (%20; bekler/"
        "stoperler için top kapma-müdahale-hava topu, orta saha için pas-dribbling"
        "-top kapma, kanat/10 için key pass-büyük şans-dribbling, santrafor için "
        "gol-xG-isabetli şut, kaleci için goals prevented-kurtarış).\n",
        "- **R — Radar:** Sofascore attribute beşgeni (saha oyuncusu: attacking/"
        "technical/tactical/defending/creativity ortalaması; kaleci: saves + "
        "tactical). Attribute verisi olmayan oyuncuda boş kalır.\n",
        "- **V — Değer:** Temel kalite (rating + hücum katkısı) / piyasa değeri; "
        "hafif gençlik ayarı. Ucuz ama iyi yerli oyuncuları öne çıkarır.\n",
        "- **Konsensüs:** Üç modelin ortalaması. **Uyum** = kaç modelde ≥70 "
        "(3 üzerinden; 3 = her modelde üst dilim).\n",
        "**Gerçekçi hedef filtresi:** ulaşılmaz elit (piyasa değeri tavanı üstü, "
        "ör. Arda Güler 87M / Kenan Yıldız 72M / Can Uzun 44M) ve Fenerbahçe'nin "
        "kendi oyuncuları listeden çıkarıldı.\n",
        "## Yerli U23 gerçekçi hedefler (konsensüs)\n",
        "| # | Oyuncu | Yaş | Mevki | Kulüp | Lig | Kons | P | R | V | Uyum | Değer(M€) |",
        "|---|--------|-----|-------|-------|-----|------|---|---|---|------|-----------|",
    ]
    top = yer.sort_values("Konsensus", ascending=False)
    for i, r in enumerate(top.itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}" if pd.notna(r.market_value_eur) else "?"
        R = f"{r.R:.0f}" if pd.notna(r.R) else "-"
        V = f"{r.V:.0f}" if pd.notna(r.V) else "-"
        lines.append(
            f"| {i} | {r.name} | {int(r.age)} | {LBL.get(r.spos, r.spos)} | "
            f"{r.team_name} | {r.tournament_name} | {r.Konsensus:.0f} | {r.P:.0f} | "
            f"{R} | {V} | {r.Uyum} | {mv} |")
    Path(path).write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
