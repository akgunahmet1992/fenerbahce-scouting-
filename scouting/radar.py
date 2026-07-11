"""Percentile/pizza radar — bir oyuncunun (ops. iki oyuncunun) tema profili.

composite.py'nin 7 tema skorunu (0-100, mevki içi) matplotlib polar grafikte
çizer → scouting/output/radar_<oyuncu>.png. İki oyuncu verilirse üst üste bindirip
karşılaştırır (ör. hedef vs alternatif).

Kullanım:
    python scouting/radar.py --player "Deniz Gul"
    python scouting/radar.py --player "Kenan Yildiz" --compare "Basar Onal"
"""
from __future__ import annotations

import argparse

import matplotlib
matplotlib.use("Agg")  # başsız (dosyaya yaz)
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import OUTPUT_DIR, load_players  # noqa: E402
from composite import THEME_NAMES, add_composites, add_spos  # noqa: E402


def _find(df: pd.DataFrame, name: str):
    hits = df[df["name"].fillna("").str.contains(name, case=False, regex=False)]
    if hits.empty:
        return None
    return hits.sort_values("minutes_played", ascending=False).iloc[0]


def _slug(name: str) -> str:
    return "".join(c if c.isalnum() else "_" for c in name).strip("_")[:40]


def make_radar(players: list[pd.Series], out_path) -> None:
    labels = THEME_NAMES
    n = len(labels)
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False).tolist()
    angles += angles[:1]

    fig, ax = plt.subplots(figsize=(7, 7), subplot_kw=dict(polar=True))
    colors = ["#1f77b4", "#d62728"]
    for i, p in enumerate(players):
        vals = [float(p[t]) if pd.notna(p[t]) else 0.0 for t in labels]
        vals += vals[:1]
        c = colors[i % len(colors)]
        ax.plot(angles, vals, color=c, linewidth=2,
                label=f"{p['name']} ({p['spos']})")
        ax.fill(angles, vals, color=c, alpha=0.25)

    ax.set_xticks(angles[:-1])
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylim(0, 100)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(["20", "40", "60", "80", "100"], fontsize=8, color="gray")
    ax.set_title("Tema profili (mevki ici percentile, 0-100)", fontsize=12, pad=20)
    ax.legend(loc="upper right", bbox_to_anchor=(1.25, 1.10), fontsize=9)
    fig.tight_layout()
    fig.savefig(out_path, dpi=130, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--player", required=True)
    ap.add_argument("--compare", default=None)
    ap.add_argument("--min-minutes", type=int, default=450)
    args = ap.parse_args()

    df = load_players(min_minutes=args.min_minutes)
    df = add_composites(add_spos(df))

    def s(t):
        print(str(t).encode("ascii", "replace").decode())

    p1 = _find(df, args.player)
    if p1 is None:
        s(f"'{args.player}' bulunamadi."); return
    players = [p1]
    name_part = _slug(p1["name"])
    if args.compare:
        p2 = _find(df, args.compare)
        if p2 is None:
            s(f"'{args.compare}' bulunamadi (tek oyuncu cizilecek).")
        else:
            players.append(p2)
            name_part += "_vs_" + _slug(p2["name"])

    out = OUTPUT_DIR / f"radar_{name_part}.png"
    make_radar(players, out)
    for p in players:
        s(f"{p['name']} ({p['spos']}): " + ", ".join(
            f"{t} {p[t]:.0f}" for t in THEME_NAMES if pd.notna(p[t])))
    s(f"\nPNG: {out}")


if __name__ == "__main__":
    main()
