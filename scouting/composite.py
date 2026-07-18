"""Temalı kompozit indeksler — mevki içinde 0-100 percentile.

Ham/gelişmiş statları futbolcu-anlamlı temalara gruplar ve her temayı oyuncunun
KENDİ mevkisindeki (spos) dağılıma göre 0-100 yüzdeliğe çevirir. Böylece "bu
stoper, stoperler arasında savunmada %90" gibi okunur. Tüm diğer modeller
(roles, value_model, similarity, potential, style_fit, radar) bu tema skorlarını
temel alır → tek tutarlı kaynak.

Understat varsa xG/xA onunla (npxG/xA) güçlendirilir; yoksa Sofascore xG/xA.
Eksik kolonlar (ör. ALTER henüz çalışmadıysa) sessizce atlanır → script kırılmaz.

Kullanım (tek başına, sağlama için):
    python scouting/composite.py --max-age 40 --top 20
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
import yaml

from common import OUTPUT_DIR, load_players, pct, per90

# Lig gücü katsayısı yoksa (dosya yok / lig tabloda değil) nötr varsayılan
DEFAULT_LEAGUE_COEF = 0.65
LEAGUE_STRENGTH_FILE = Path(__file__).resolve().parent.parent / "config" / "league_strength.yaml"

# detailed_positions ilk kodu -> spesifik mevki
POS_MAP = {"GK":"GK","G":"GK","DL":"LB","DR":"RB","DC":"CB","DM":"DM","MC":"CM",
           "ML":"LM","MR":"RM","AML":"LW","LW":"LW","AMR":"RW","RW":"RW",
           "AMC":"AM","ST":"ST","F":"ST"}

# tema -> [(kolon, dönüşüm, ters_mi)]
#   dönüşüm: "per90" sayım statı 90 dk'ya normalize | "level" zaten oranlı (%/rating)
#   ters_mi: True ise düşük olması iyi (dispossessed gibi) → 100-pct
THEMES = {
    "Bitiricilik": [("goals", "per90", False), ("xg_best", "per90", False),
                    ("shots_on_target", "per90", False),
                    ("goals_inside_box", "per90", False),
                    ("headed_goals", "per90", False)],
    "SansYaratma": [("assists", "per90", False), ("xa_best", "per90", False),
                    ("key_passes", "per90", False),
                    ("big_chances_created", "per90", False),
                    ("accurate_crosses", "per90", False),
                    ("pass_to_assist", "per90", False)],
    "Ilerletme":   [("successful_dribbles", "per90", False),
                    ("accurate_long_balls", "per90", False),
                    ("passes_opp_half", "per90", False), ("touches", "per90", False)],
    "TopKoruma":   [("accurate_passes_pct", "level", False),
                    ("dispossessed", "per90", True),
                    ("possession_lost", "per90", True)],
    "Savunma":     [("tackles", "per90", False), ("interceptions", "per90", False),
                    ("clearances", "per90", False), ("ball_recovery", "per90", False),
                    ("blocked_shots", "per90", False),
                    ("possession_won_att_third", "per90", False),
                    ("ground_duels_won_pct", "level", False)],
    "Hava":        [("aerial_duels_won", "per90", False),
                    ("aerial_duels_won_pct", "level", False)],
    "Kaleci":      [("saves", "per90", False), ("goals_prevented", "per90", False),
                    ("penalties_saved", "per90", False), ("high_claims", "per90", False),
                    ("clean_sheet", "per90", False),
                    ("accurate_goal_kicks", "per90", False)],
}
THEME_NAMES = list(THEMES.keys())
# Saha oyuncusu genel skorunda kullanılan temalar (Kaleci hariç)
FIELD_THEMES = ["Bitiricilik", "SansYaratma", "Ilerletme", "TopKoruma", "Savunma", "Hava"]


def load_league_coeffs() -> dict[int, float]:
    """config/league_strength.yaml → {tournament_id: coefficient}. Dosya yoksa boş."""
    if not LEAGUE_STRENGTH_FILE.exists():
        return {}
    data = yaml.safe_load(LEAGUE_STRENGTH_FILE.read_text(encoding="utf-8")) or {}
    out: dict[int, float] = {}
    for tid, v in (data.get("leagues") or {}).items():
        try:
            out[int(tid)] = float(v.get("coefficient", 1.0))
        except (TypeError, ValueError):
            continue
    return out


def add_spos(df: pd.DataFrame) -> pd.DataFrame:
    def spos(d, c):
        if isinstance(d, str) and d.strip():
            f = d.split(",")[0].strip().upper()
            if f in POS_MAP:
                return POS_MAP[f]
        return {"G": "GK", "D": "CB", "M": "CM", "F": "ST"}.get(c, "CM")
    df = df.copy()
    df["spos"] = [spos(d, c) for d, c in zip(df["detailed_positions"], df["position"])]
    return df


def _coalesce_xg(df: pd.DataFrame) -> pd.DataFrame:
    """xg_best/xa_best: Understat (npxG/xA) varsa onu, yoksa Sofascore'u kullan."""
    df["xg_best"] = df.get("expected_goals")
    if "understat_npxg" in df.columns:
        df["xg_best"] = df["understat_npxg"].where(
            df["understat_npxg"].notna(), df.get("expected_goals"))
    df["xa_best"] = df.get("expected_assists")
    if "understat_xa" in df.columns:
        df["xa_best"] = df["understat_xa"].where(
            df["understat_xa"].notna(), df.get("expected_assists"))
    return df


def add_composites(df: pd.DataFrame) -> pd.DataFrame:
    """df'e THEME_NAMES kolonlarını (mevki-içi 0-100) + genel skorları ekler."""
    if "spos" not in df.columns:
        df = add_spos(df)
    df = _coalesce_xg(df)

    for theme, metrics in THEMES.items():
        member_pcts = []
        for col, kind, invert in metrics:
            if col not in df.columns:
                continue
            series = per90(df, col) if kind == "per90" else pd.to_numeric(
                df[col], errors="coerce")
            df["_m"] = series
            p = df.groupby("spos")["_m"].transform(pct)
            if invert:
                p = 100 - p
            member_pcts.append(p)
        if member_pcts:
            df[theme] = pd.concat(member_pcts, axis=1).mean(axis=1, skipna=True)
        else:
            df[theme] = pd.NA
    df.drop(columns=[c for c in ["_m"] if c in df.columns], inplace=True)

    # Genel skor: kaleci ise Kaleci teması; saha oyuncusu ise saha temaları ort.
    field_mean = df[FIELD_THEMES].mean(axis=1, skipna=True)
    df["Genel"] = field_mean.where(df["spos"] != "GK", df["Kaleci"])

    # Lig-gücü düzeltmesi: Süper Lig'de %90 ≠ Premier League'de %90.
    # Genel (ham) lig-içi bağlam için korunur; Genel_adj lig-ötesi adil kıyas.
    coeffs = load_league_coeffs()
    if coeffs and "tournament_id" in df.columns:
        df["lig_katsayi"] = df["tournament_id"].map(coeffs).fillna(DEFAULT_LEAGUE_COEF)
    else:
        df["lig_katsayi"] = 1.0  # katsayı yoksa geriye uyumlu (Genel_adj == Genel)
    df["Genel_adj"] = df["Genel"] * df["lig_katsayi"]
    return df


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()

    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    df = add_composites(add_spos(df))

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    cols = (["name", "age", "spos", "team_name", "tournament_name"]
            + THEME_NAMES + ["Genel", "lig_katsayi", "Genel_adj"])
    out = df[cols].copy()
    num = THEME_NAMES + ["Genel", "Genel_adj"]
    out[num] = out[num].round(0)
    out["lig_katsayi"] = out["lig_katsayi"].round(3)
    out.to_csv(OUTPUT_DIR / "composites.csv", index=False, encoding="utf-8-sig")
    s(f"CSV: {OUTPUT_DIR / 'composites.csv'} ({len(out)} oyuncu)")

    # Lig-düzeltme sağlaması: aynı ham Genel'de güçlü lig daha yüksek Genel_adj almalı
    s("\n=== Lig-duzeltilmis Genel (Genel_adj) — ilk 15 ===")
    for r in df.sort_values("Genel_adj", ascending=False).head(15).itertuples(index=False):
        s(f"  {r.Genel_adj:.0f} (ham {r.Genel:.0f} x{r.lig_katsayi:.2f}) | "
          f"{r.name} ({r.spos}) {r.team_name} [{r.tournament_name}]")

    # Sağlama: golcüde Bitiricilik, stoperde Savunma, kalecide Kaleci üstte olmalı
    for theme in ["Bitiricilik", "Savunma", "Kaleci"]:
        s(f"\n=== En yuksek {theme} ===")
        top = df.sort_values(theme, ascending=False).head(args.top)
        for r in top.itertuples(index=False):
            s(f"  {getattr(r, theme):.0f} | {r.name} ({r.spos}) {r.team_name}")


if __name__ == "__main__":
    main()
