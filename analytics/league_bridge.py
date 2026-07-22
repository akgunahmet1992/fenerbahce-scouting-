"""WP2.2 — lig köprüsü: maç-rating ~ oyuncu_etkisi + lig_etkisi + ev/dep
(sparse ridge). Lig-değiştiren oyuncular köprüyü kurar; ClubElo sadece sanity.
Genel_adj'deki lig-katsayısı ÇARPIM hack'inin dürüst ikamesi.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: ALPHA_GRID, MIN_MAC_DK. Alpha 2024'te öğren → 2025'te doğrula
  (2026'ya dokunulmaz).
- Tasarım matrisi scipy.sparse KALIR (26k oyuncu one-hot dense çökertir).
- Lig etkileri leagues_dim.bridge_coefficient'a da yazılır.
- config/league_strength.yaml şekli tanınmazsa yalnız Spearman satırı atlanır.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402

ALPHA_GRID = (1.0, 10.0, 100.0, 1000.0)
MIN_MAC_DK = 20


def _design(d: pd.DataFrame, n_players: int, n_leagues: int):
    from scipy import sparse
    rows = np.arange(len(d))
    one = np.ones(len(d))
    P = sparse.csr_matrix((one, (rows, d["p_ix"])), shape=(len(d), n_players))
    L = sparse.csr_matrix((one, (rows, d["l_ix"])), shape=(len(d), n_leagues))
    H = sparse.csr_matrix(d["is_home"].to_numpy().reshape(-1, 1))
    return sparse.hstack([P, L, H]).tocsr()


def _clubelo_map() -> dict | None:
    """league_strength.yaml'ı toleranslı okur: {tournament_id: katsayı} dener."""
    try:
        import yaml
        raw = yaml.safe_load((panel.ROOT / "config" / "league_strength.yaml")
                             .read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    ce: dict = {}
    lig = raw.get("leagues") if isinstance(raw, dict) else None
    # GERCEK sema: leagues: {8: {coefficient: 0.906, elo_avg: ...}, 17: {...}}
    if isinstance(lig, dict):
        for tid, v in lig.items():
            val = None
            if isinstance(v, dict):
                val = v.get("coefficient", v.get("elo_avg",
                            v.get("katsayi", v.get("strength"))))
            elif isinstance(v, (int, float)):
                val = v
            if isinstance(val, (int, float)):
                try:
                    ce[int(tid)] = float(val)
                except (TypeError, ValueError):
                    continue
    elif isinstance(lig, list):  # eski liste sema (geriye donuk)
        for l in lig:
            if isinstance(l, dict) and l.get("tournament_id") is not None:
                val = l.get("coefficient", l.get("katsayi", l.get("strength")))
                if isinstance(val, (int, float)):
                    ce[int(l["tournament_id"])] = float(val)
    return ce or None


def run(engine, quick: bool = False) -> dict:
    from sklearn.linear_model import Ridge
    from sqlalchemy import text

    pm = panel.load_player_matches(engine)
    d = pm[pm["rating"].notna() & (pm["minutes_played"] >= MIN_MAC_DK)].copy()
    if panel.yetersiz(len(d), 300 if quick else 5000, "league_bridge: mac-rating"):
        return {"ok": True, "skipped": True, "not": "yetersiz veri"}
    if d["tournament_id"].nunique() < 2:
        return {"ok": True, "skipped": True,
                "not": "tek lig var — kopru kurulamaz (tam kosuda hesaplanir)"}
    d["is_home"] = (d["team_id"] == d["home_team_id"]).astype(float)
    d["p_ix"], p_idx = pd.factorize(d["player_id"])
    d["l_ix"], l_idx = pd.factorize(d["tournament_id"])
    X = _design(d, len(p_idx), len(l_idx))
    y = d["rating"].to_numpy(float)
    w = (d["minutes_played"] / 90.0).to_numpy(float)

    tr = (d["season_end"] <= 2024).to_numpy()
    va = (d["season_end"] == 2025).to_numpy()
    best_alpha = 10.0
    if tr.sum() > 500 and va.sum() > 200:
        best_mse = None
        for a in ALPHA_GRID:
            mdl = Ridge(alpha=a, fit_intercept=True, solver="sparse_cg")
            mdl.fit(X[tr], y[tr], sample_weight=w[tr])
            mse = float(np.average((mdl.predict(X[va]) - y[va]) ** 2, weights=w[va]))
            panel.s(f"  alpha={a:g}: val(2025) MSE={mse:.4f}")
            if best_mse is None or mse < best_mse:
                best_alpha, best_mse = a, mse
    else:
        panel.s("  (alpha secimi icin 2024/2025 az — varsayilan alpha=10)")

    final = Ridge(alpha=best_alpha, fit_intercept=True, solver="sparse_cg")
    final.fit(X, y, sample_weight=w)
    lig_eff = pd.Series(final.coef_[len(p_idx):len(p_idx) + len(l_idx)],
                        index=[int(t) for t in l_idx])
    lig_eff -= lig_eff.mean()  # merkezle: goreli lig etkisi
    ev_avantaj = float(final.coef_[-1])
    n_bridge = int((d.groupby("player_id")["tournament_id"].nunique() >= 2).sum())

    # ISARET KONVANSIYONU (2026-07-20 dogrulandi, DEGISTIRME):
    # Katsayi "lig gucu" DEGIL, RATING SISMESI olcer: ayni oyuncu guclu ligde
    # DAHA DUSUK Sofascore rating'i alir -> guclu lig NEGATIF katsayi alir
    # (olcum: PL -0.099, Serie A -0.051 ... Belcika/Danimarka/Eredivisie +0.055).
    # bridge_rating = rating - lig_eff oldugundan guclu lig oyuncusu DOGRU
    # sekilde YUKARI duzeltilir. Bu yuzden ClubElo ile NEGATIF korelasyon
    # BEKLENEN sonuctur; pozitif cikarsa isaret ters demektir.
    spearman_txt = "ClubElo karsilastirmasi: yaml sekli taninamadi, atlandi"
    ce = _clubelo_map()
    if ce:
        both = pd.DataFrame({"bridge": lig_eff}).join(
            pd.Series(ce, name="clubelo"), how="inner").dropna()
        if len(both) >= 4:
            rho = float(both["bridge"].rank().corr(both["clubelo"].rank()))
            yorum = ("BEKLENEN (guclu ligde yuksek rating almak zor)" if rho < -0.2
                     else "TERS ISARET — incele!" if rho > 0.2
                     else "zayif iliski (n kucuk olabilir)")
            spearman_txt = (f"ClubElo Spearman rho = {rho:.3f} (n={len(both)}) — "
                            f"{yorum}")

    with engine.begin() as conn:
        for tid, val in lig_eff.items():
            conn.execute(text("UPDATE leagues_dim SET bridge_coefficient=:c "
                              "WHERE tournament_id=:t"),
                         {"c": round(float(val), 3), "t": int(tid)})

    ps = panel.player_seasons(pm)
    ps["bridge_rating"] = ps["rating_dk"] - ps["lig"].map(lig_eff)
    panel.save_metric("bridge", ps[["player_id", "season_end", "bridge_rating"]])

    lines = ["# WP2.2 league_bridge raporu", "",
             f"alpha={best_alpha:g} | ev avantaji={ev_avantaj:+.3f} | "
             f"2+ ligde oynayan (kopru) oyuncu = {n_bridge}", "",
             "Lig etkileri = RATING SISMESI (merkezlenmis).",
             "NEGATIF = ayni oyuncu burada daha DUSUK rating aliyor = ZOR/guclu lig.",
             "bridge_rating = rating - lig_etkisi (guclu lig oyuncusu yukari duzeltilir).",
             ""]
    for tid, val in lig_eff.sort_values(ascending=False).items():
        lines.append(f"- lig {tid}: {val:+.3f}")
    lines += ["", spearman_txt]
    panel.write_report("league_bridge_report.md", "\n".join(lines))
    panel.s(f"  {spearman_txt}")
    return {"ok": True, "not": f"alpha={best_alpha:g}, kopru oyuncusu={n_bridge}"}
