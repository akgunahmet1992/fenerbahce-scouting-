"""WP3.1 — Poisson takım modeli (Dixon-Coles'a giden yol).
gol ~ atak(takım) + savunma(rakip) + ev  (log-link Poisson, lig-İÇİ model).
ρ (düşük-skor bağımlılık düzeltmesi) bu sürümde YOK — önce bağımsız Poisson
yakınsar, ρ sonra eklenir (BLUEPRINT §I.2 playbook).

=== OPUS/SONNET NOTU ===
- OYNANABILIR: MIN_MAC (takım filtresi), PoissonRegressor alpha'sı.
- Değerlendirme: train = season_end<=2025, test = 2026; log-loss vs
  sabit-frekans baseline. Test yılında tuning YASAK.
- Çıktı: analytics/output/team_strengths.csv (S13 kazanma-katkısı okur) +
  team_model_report.md.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import season_end_year  # noqa: E402

MAX_GOL = 10
MIN_MAC = 20


def _long(ms: pd.DataFrame) -> pd.DataFrame:
    """Maç başına iki satır: (takım, rakip, ev bayrağı, atılan gol)."""
    keep = ["match_id", "season_end", "tournament_id"]
    a = ms[keep + ["home_team_id", "away_team_id", "home_score"]].rename(
        columns={"home_team_id": "takim", "away_team_id": "rakip", "home_score": "gol"})
    a["ev"] = 1.0
    b = ms[keep + ["away_team_id", "home_team_id", "away_score"]].rename(
        columns={"away_team_id": "takim", "home_team_id": "rakip", "away_score": "gol"})
    b["ev"] = 0.0
    return pd.concat([a, b], ignore_index=True)


def _fit_league(d: pd.DataFrame):
    from scipy import sparse
    from sklearn.linear_model import PoissonRegressor
    d = d.dropna(subset=["gol", "takim", "rakip"]).copy()
    say = d.groupby("takim")["match_id"].nunique()
    ok_teams = set(say[say >= MIN_MAC].index)
    d = d[d["takim"].isin(ok_teams) & d["rakip"].isin(ok_teams)]
    if len(d) < 100:
        return None
    d["a_ix"], a_idx = pd.factorize(d["takim"])
    d["s_ix"], s_idx = pd.factorize(d["rakip"])
    rows, one = np.arange(len(d)), np.ones(len(d))
    A = sparse.csr_matrix((one, (rows, d["a_ix"])), shape=(len(d), len(a_idx)))
    S = sparse.csr_matrix((one, (rows, d["s_ix"])), shape=(len(d), len(s_idx)))
    H = sparse.csr_matrix(d["ev"].to_numpy().reshape(-1, 1))
    X = sparse.hstack([A, S, H]).tocsr()
    mdl = PoissonRegressor(alpha=1e-3, max_iter=1000)
    mdl.fit(X, d["gol"].to_numpy(float))
    return {"atak": pd.Series(mdl.coef_[:len(a_idx)], index=a_idx),
            "savunma": pd.Series(mdl.coef_[len(a_idx):len(a_idx) + len(s_idx)], index=s_idx),
            "ev": float(mdl.coef_[-1]), "sabit": float(mdl.intercept_),
            "takimlar": ok_teams}


def _probs(mu_h: float, mu_a: float):
    """Skor ızgarasından (0..MAX_GOL) 1/X/2 olasılıkları."""
    from scipy.stats import poisson
    gh = poisson.pmf(np.arange(MAX_GOL + 1), max(mu_h, 0.01))
    ga = poisson.pmf(np.arange(MAX_GOL + 1), max(mu_a, 0.01))
    M = np.outer(gh, ga)
    M /= M.sum()
    return float(np.tril(M, -1).sum()), float(np.trace(M)), float(np.triu(M, 1).sum())


def _sonuc(hs, as_):  # noqa: ANN001
    return "1" if hs > as_ else ("X" if hs == as_ else "2")


def run(engine, quick: bool = False) -> dict:
    ms = pd.read_sql("SELECT match_id, tournament_id, season_label, home_team_id, "
                     "away_team_id, home_score, away_score FROM matches "
                     "WHERE status='finished' AND home_score IS NOT NULL", engine)
    ms["season_end"] = ms["season_label"].map(season_end_year)
    if panel.yetersiz(len(ms), 60 if quick else 1000, "team_model: skorlu mac"):
        return {"ok": True, "skipped": True, "not": "yetersiz mac"}

    lines = ["# WP3.1 Poisson takim modeli raporu", "",
             "Model: gol ~ atak + savunma + ev (log-link Poisson, lig-ici).",
             "rho (dusuk-skor duzeltmesi) SONRAKI iterasyon (§I.2).", ""]
    strengths, ll_m_all, ll_b_all = [], [], []
    for tid, g in ms.groupby("tournament_id"):
        tr, te = g[g["season_end"] <= 2025], g[g["season_end"] == 2026]
        fit = _fit_league(_long(tr)) if len(tr) else None
        if fit is None:
            lines.append(f"- lig {tid}: train verisi yetersiz, atlandi")
        else:
            freq = tr.apply(lambda r: _sonuc(r["home_score"], r["away_score"]),
                            axis=1).value_counts(normalize=True)
            freq = freq.reindex(["1", "X", "2"]).fillna(1 / 3)
            ll_m, ll_b = [], []
            for _, r in te.iterrows():
                if (r["home_team_id"] not in fit["takimlar"]
                        or r["away_team_id"] not in fit["takimlar"]):
                    continue
                mu_h = np.exp(fit["sabit"] + fit["atak"].get(r["home_team_id"], 0.0)
                              + fit["savunma"].get(r["away_team_id"], 0.0) + fit["ev"])
                mu_a = np.exp(fit["sabit"] + fit["atak"].get(r["away_team_id"], 0.0)
                              + fit["savunma"].get(r["home_team_id"], 0.0))
                p1, px, p2 = _probs(mu_h, mu_a)
                o = _sonuc(r["home_score"], r["away_score"])
                ll_m.append(-np.log(max({"1": p1, "X": px, "2": p2}[o], 1e-9)))
                ll_b.append(-np.log(max(float(freq[o]), 1e-9)))
            if ll_m:
                m_, b_ = float(np.mean(ll_m)), float(np.mean(ll_b))
                ll_m_all += ll_m
                ll_b_all += ll_b
                lines.append(f"- lig {tid}: test log-loss {m_:.4f} vs baseline "
                             f"{b_:.4f} (n={len(ll_m)}) -> "
                             f"{'GECTI' if m_ < b_ else 'gecemedi'}")
            else:
                lines.append(f"- lig {tid}: 2026 test eslesmesi yok")
        ffull = _fit_league(_long(g))
        if ffull:
            for t in ffull["atak"].index:
                strengths.append({"tournament_id": int(tid), "team_id": int(t),
                                  "atak": float(ffull["atak"][t]),
                                  "savunma": float(ffull["savunma"].get(t, 0.0)),
                                  "sabit": ffull["sabit"], "ev": ffull["ev"]})
    if strengths:
        panel.OUT.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(strengths).to_csv(panel.OUT / "team_strengths.csv", index=False)
    sonuc = "2026 test maci bulunamadi"
    if ll_m_all:
        m_, b_ = float(np.mean(ll_m_all)), float(np.mean(ll_b_all))
        sonuc = (f"TOPLAM test log-loss: model {m_:.4f} vs baseline {b_:.4f} -> "
                 f"{'GECTI' if m_ < b_ else 'GECEMEDI (Fable incelemesine not)'}")
        lines += ["", sonuc]
        panel.s(f"  {sonuc}")
    panel.write_report("team_model_report.md", "\n".join(lines))
    return {"ok": True, "not": sonuc}
