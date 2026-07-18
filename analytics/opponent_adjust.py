"""WP2.3 — rakip-düzeltmesi + form pencereleri.
rating ~ b0 + b1·rakip_gücü + b2·ev  (katsayılar ≤2025 verisinde öğrenilir);
artık = bağlam-düzeltilmiş performans. compute_adjusted()/form_windows()'u
week_form (S14) ve player_fit (S12) de kullanır — imzaları bozma.

=== OPUS/SONNET NOTU ===
- Rakip gücü = rakip takımın o sezonki ortalama oyuncu-maç rating'i
  (WP3.1 takım modeli henüz bu aşamada girdi DEĞİL — BLUEPRINT §D böyle diyor).
- OYNANABILIR: MIN_MAC_DK, pencere boyları. DEĞİŞMEZ: katsayı fit'ine 2026
  karıştırılmaz.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402

MIN_MAC_DK = 20


def compute_adjusted(engine) -> pd.DataFrame:
    """Maç-bazlı düzeltilmiş rating (adj_rating kolonu eklenmiş maç paneli)."""
    pm = panel.load_player_matches(engine)
    d = pm[pm["rating"].notna() & (pm["minutes_played"] >= MIN_MAC_DK)].copy()
    if d.empty:
        return d
    d["is_home"] = (d["team_id"] == d["home_team_id"]).astype(float)
    d["opp_id"] = np.where(d["is_home"] == 1, d["away_team_id"], d["home_team_id"])
    guc = (d.groupby(["team_id", "season_end"])["rating"].mean()
           .rename("opp_guc").reset_index()
           .rename(columns={"team_id": "opp_id"}))
    d = d.merge(guc, on=["opp_id", "season_end"], how="left")
    d["opp_guc"] = d["opp_guc"].fillna(d["rating"].mean())
    fit = d[d["season_end"] <= 2025]
    if len(fit) < 200:  # quick: az veri — tum veriyle (tam kosuda kendiliginden duzelir)
        fit = d
    A = np.column_stack([np.ones(len(fit)), fit["opp_guc"].to_numpy(float),
                         fit["is_home"].to_numpy(float)])
    coef, *_ = np.linalg.lstsq(A, fit["rating"].to_numpy(float), rcond=None)
    pred = coef[0] + coef[1] * d["opp_guc"] + coef[2] * d["is_home"]
    d["adj_rating"] = d["rating"] - pred + d["rating"].mean()  # yorumlanabilir olcek
    d.attrs["coef"] = [float(c) for c in coef]
    return d


def form_windows(engine, pencereler=(5, 10)) -> pd.DataFrame:
    """Oyuncu başına son-N maç dk-ağırlıklı düzeltilmiş rating (S14 girdi)."""
    d = compute_adjusted(engine)
    if d.empty:
        return d
    d = d.sort_values("match_date")
    out = []
    for pid, g in d.groupby("player_id"):
        son_sezon = g[g["season_end"] == g["season_end"].max()]
        rec = {"player_id": int(pid),
               "team_id": g["team_id"].iloc[-1],
               "season_id": g["season_id"].iloc[-1],
               "adj_rating_season": float(np.average(
                   son_sezon["adj_rating"], weights=son_sezon["minutes_played"]))}
        for n in pencereler:
            t = g.tail(n)
            rec[f"form{n}"] = float(np.average(t["adj_rating"],
                                               weights=t["minutes_played"]))
            rec[f"dk{n}"] = int(t["minutes_played"].sum())
        out.append(rec)
    return pd.DataFrame(out)


def run(engine, quick: bool = False) -> dict:
    d = compute_adjusted(engine)
    if panel.yetersiz(len(d), 200 if quick else 3000, "opponent_adjust: mac"):
        return {"ok": True, "skipped": True, "not": "yetersiz veri"}
    coef = d.attrs.get("coef", [float("nan")] * 3)
    panel.s(f"  katsayilar: sabit={coef[0]:.3f} rakip={coef[1]:.3f} ev={coef[2]:.3f}")

    d["ax"] = d["adj_rating"] * d["minutes_played"]
    ps = d.groupby(["player_id", "season_end"]).agg(
        ax=("ax", "sum"), dk=("minutes_played", "sum"),
        name=("player_name", "first"), opp_ort=("opp_guc", "mean"),
        ham=("rating", "mean")).reset_index()
    ps["adj_rating"] = ps["ax"] / ps["dk"]
    panel.save_metric("opponent_adj", ps[["player_id", "season_end", "adj_rating"]])

    lines = ["# WP2.3 opponent_adjust raporu", "",
             f"katsayilar (<=2025 fit): sabit={coef[0]:.3f}, "
             f"rakip_gucu={coef[1]:.3f}, ev={coef[2]:.3f}", ""]
    son = ps[(ps["season_end"] == ps["season_end"].max()) & (ps["dk"] >= 900)].copy()
    if len(son) >= 20:
        son["ham_sira"] = son["ham"].rank(ascending=False)
        son["adj_sira"] = son["adj_rating"].rank(ascending=False)
        son["kayma"] = son["ham_sira"] - son["adj_sira"]
        lines.append("Kolay fiksturle SISEN (duzeltmeyle sirasi dusen) ornek vakalar:")
        for _, r in son.nsmallest(5, "kayma").iterrows():
            lines.append(f"- {r['name']}: ham sira {int(r['ham_sira'])} -> "
                         f"adj sira {int(r['adj_sira'])} (rakip ort {r['opp_ort']:.2f})")
        lines.append("")
        lines.append("Zor fiksturde EZILEN (duzeltmeyle yukselen) ornek vakalar:")
        for _, r in son.nlargest(5, "kayma").iterrows():
            lines.append(f"- {r['name']}: ham sira {int(r['ham_sira'])} -> "
                         f"adj sira {int(r['adj_sira'])} (rakip ort {r['opp_ort']:.2f})")
    else:
        lines.append("(ornek vaka icin son sezonda dk>=900 oyuncu az — tam veride dolar)")
    panel.write_report("opponent_adjust_report.md", "\n".join(lines))
    return {"ok": True, "not": "rapor: analytics/output/opponent_adjust_report.md"}
