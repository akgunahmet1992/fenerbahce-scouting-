"""Rol şablonları — mevkiye değil ROLE göre skorlama.

Her rol, `composite.py` tema skorlarının (0-100) ağırlıklı toplamıdır ve yalnızca
uygun mevkilerde (spos) hesaplanır. Böylece "bu santrafor bir poacher olarak ne
kadar iyi" ya da "bu stoper top-oynayan stoper rolüne ne kadar uygun" sorusu
yanıtlanır. Fenerbahçe'nin sistemine uygun rolü seçip aday sıralarsın.

Kullanım:
    python scouting/roles.py --list
    python scouting/roles.py --role poacher --max-age 23 --top 20
"""
from __future__ import annotations

import argparse

import pandas as pd

from common import OUTPUT_DIR, load_players
from composite import add_composites, add_spos

# rol -> {etiket, uygun mevkiler, tema ağırlıkları (toplam ~1)}
ROLES = {
    # --- Santrafor ---
    "poacher": {"label": "Poacher (bitirici 9)", "pos": {"ST"},
                "w": {"Bitiricilik": 0.60, "Hava": 0.15, "Ilerletme": 0.15, "SansYaratma": 0.10}},
    "pressing_forward": {"label": "Pressing forvet", "pos": {"ST"},
                "w": {"Bitiricilik": 0.35, "Savunma": 0.30, "Ilerletme": 0.20, "Hava": 0.15}},
    "target_man": {"label": "Hedef adam (target man)", "pos": {"ST"},
                "w": {"Hava": 0.40, "Bitiricilik": 0.35, "SansYaratma": 0.15, "TopKoruma": 0.10}},
    # --- Kanat ---
    "inside_forward": {"label": "İç kanat (inside forward)", "pos": {"LW", "RW"},
                "w": {"Bitiricilik": 0.35, "Ilerletme": 0.30, "SansYaratma": 0.35}},
    "winger": {"label": "Klasik kanat (ortacı)", "pos": {"LW", "RW", "LM", "RM"},
                "w": {"SansYaratma": 0.45, "Ilerletme": 0.35, "Bitiricilik": 0.20}},
    # --- Ofansif orta ---
    "playmaker_10": {"label": "Oyun kuran 10", "pos": {"AM"},
                "w": {"SansYaratma": 0.50, "Ilerletme": 0.30, "TopKoruma": 0.20}},
    # --- Merkez orta ---
    "mezzala": {"label": "Mezzala (ofansif 8)", "pos": {"CM", "AM"},
                "w": {"Ilerletme": 0.30, "SansYaratma": 0.30, "Bitiricilik": 0.20, "Savunma": 0.20}},
    "box_to_box": {"label": "Box-to-box 8", "pos": {"CM"},
                "w": {"Savunma": 0.30, "Ilerletme": 0.30, "SansYaratma": 0.20, "Bitiricilik": 0.20}},
    "deep_playmaker": {"label": "Derin oyun kurucu (DLP)", "pos": {"DM", "CM"},
                "w": {"TopKoruma": 0.35, "Ilerletme": 0.35, "Savunma": 0.30}},
    "ball_winner": {"label": "Ön libero (ball-winner)", "pos": {"DM"},
                "w": {"Savunma": 0.50, "TopKoruma": 0.25, "Hava": 0.25}},
    # --- Bek ---
    "attacking_fb": {"label": "Bindiren bek", "pos": {"LB", "RB"},
                "w": {"SansYaratma": 0.35, "Ilerletme": 0.30, "Savunma": 0.20, "Hava": 0.15}},
    "inverted_fb": {"label": "Ters/iç bek", "pos": {"LB", "RB"},
                "w": {"TopKoruma": 0.30, "Ilerletme": 0.30, "Savunma": 0.25, "SansYaratma": 0.15}},
    # --- Stoper ---
    "ball_playing_cb": {"label": "Top-oynayan stoper", "pos": {"CB"},
                "w": {"Savunma": 0.30, "TopKoruma": 0.30, "Hava": 0.20, "Ilerletme": 0.20}},
    "stopper_cb": {"label": "Klasik stoper", "pos": {"CB"},
                "w": {"Savunma": 0.45, "Hava": 0.35, "TopKoruma": 0.20}},
    # --- Kaleci ---
    "shot_stopper_gk": {"label": "Shot-stopper kaleci", "pos": {"GK"},
                "w": {"Kaleci": 1.0}},
    "sweeper_gk": {"label": "Sweeper/oyun kuran kaleci", "pos": {"GK"},
                "w": {"Kaleci": 0.70, "TopKoruma": 0.30}},
}


def role_fit(df: pd.DataFrame, role_key: str) -> pd.Series:
    """Uygun mevkideki oyunculara rol-uyum skoru (0-100); diğerleri NaN."""
    role = ROLES[role_key]
    eligible = df["spos"].isin(role["pos"])
    score = pd.Series(0.0, index=df.index)
    total_w = 0.0
    for theme, w in role["w"].items():
        score = score + df[theme].fillna(0) * w
        total_w += w
    score = score / total_w if total_w else score
    return score.where(eligible, other=pd.NA)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--role", help="Rol anahtarı (--list ile göster)")
    ap.add_argument("--list", action="store_true", help="Rolleri listele ve çık")
    ap.add_argument("--min-minutes", type=int, default=600)
    ap.add_argument("--max-age", type=int, default=40)
    ap.add_argument("--max-value", type=float, default=None, help="Piyasa değeri tavanı (EUR)")
    ap.add_argument("--top", type=int, default=20)
    args = ap.parse_args()

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    if args.list or not args.role:
        s("=== ROLLER ===")
        for k, r in ROLES.items():
            s(f"  {k:18} | {r['label']:28} | mevki: {', '.join(sorted(r['pos']))}")
        if not args.role:
            return
    if args.role not in ROLES:
        s(f"Bilinmeyen rol: {args.role}. --list ile bak."); return

    df = load_players(min_minutes=args.min_minutes, max_age=args.max_age)
    df = add_composites(add_spos(df))
    if args.max_value is not None:
        df = df[df["market_value_eur"].isna() | (df["market_value_eur"] <= args.max_value)]
    df["role_fit"] = role_fit(df, args.role)
    ranked = df[df["role_fit"].notna()].sort_values("role_fit", ascending=False)

    role = ROLES[args.role]
    s(f"\n=== {role['label']} [{args.role}] — top {args.top} "
      f"(mevki {', '.join(sorted(role['pos']))}) ===")
    for i, r in enumerate(ranked.head(args.top).itertuples(index=False), 1):
        mv = f"{r.market_value_eur/1e6:.1f}M" if pd.notna(r.market_value_eur) else "?"
        s(f"{i:2d}. {r.role_fit:.0f} | {r.name} ({int(r.age)}) {r.spos} | "
          f"{r.team_name} [{r.tournament_name}] | rating {r.rating:.2f} | {mv}")

    out_cols = ["name", "age", "spos", "team_name", "tournament_name", "rating",
                "market_value_eur", "role_fit"]
    ranked[out_cols].to_csv(OUTPUT_DIR / f"role_{args.role}.csv",
                            index=False, encoding="utf-8-sig")
    s(f"\nCSV: {OUTPUT_DIR / f'role_{args.role}.csv'}")


if __name__ == "__main__":
    main()
