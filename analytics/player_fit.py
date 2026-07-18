"""WP3.3 — oyuncu × takım-stili uyumu → StilFit_v2 (uydurma StilUyum'un
GERÇEK ikamesi). *** SENARYO/ETKİLEŞİM TAHMİNİ — NEDENSEL DEĞİL ***

Yaklaşım (dürüst-basit):
StilFit_v2 = oyuncunun genel düzeltilmiş-rating'i
           + [mevki-grubu × Fener-kümesi taban ortalaması
              − mevki-grubu × oyuncunun-kendi-kümesi taban ortalaması]
Yön testi: sezonlar arası küme değiştiren oyuncularda tahmin işareti ile
gerçekleşen düzeltilmiş-rating değişim işareti karşılaştırılır.

=== OPUS/SONNET NOTU ===
- S11 (team_style) ve S6 (opponent_adjust) çıktısına bağımlıdır.
- pymysql LIKE kaçışı: pandas read_sql yolunda DAİMA %% (parametresiz sorguda
  bile pymysql %-formatlama yapar — S12'nin ilk koşusu bu yüzden düşmüştü).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import opponent_adjust, panel  # noqa: E402


def run(engine, quick: bool = False) -> dict:
    d = opponent_adjust.compute_adjusted(engine)
    if panel.yetersiz(len(d), 200 if quick else 3000, "player_fit: mac"):
        return {"ok": True, "skipped": True, "not": "yetersiz mac"}
    cl = pd.read_sql("SELECT team_id, season_id, cluster_no FROM team_style_clusters",
                     engine)
    if cl.empty:
        return {"ok": True, "skipped": True,
                "not": "team_style_clusters bos — S11 once kosmali"}
    d = d.merge(cl.rename(columns={"cluster_no": "own_cluster"}),
                on=["team_id", "season_id"], how="left")
    d = d[d["own_cluster"].notna()].copy()
    if panel.yetersiz(len(d), 150 if quick else 2000, "player_fit: kumeli mac"):
        return {"ok": True, "skipped": True, "not": "kume eslesmesi az"}
    d["pos_group"] = d["dim_position"].map(panel.POS_GROUP)

    # NOT: pandas read_sql -> exec_driver_sql -> pymysql her durumda %-formatlar;
    # LIKE deseninde DAIMA %% kullan (tek % "TypeError: must be real number" verir).
    fener = pd.read_sql("SELECT team_id, name FROM teams_dim "
                        "WHERE name LIKE '%%Fener%%'", engine)
    if fener.empty:
        return {"ok": True, "skipped": True,
                "not": "teams_dim'de Fenerbahce yok (Super Lig cekimi eksik?)"}
    fid = int(fener["team_id"].iloc[0])
    fcl = cl[cl["team_id"] == fid].sort_values("season_id")["cluster_no"]
    if fcl.empty:
        return {"ok": True, "skipped": True, "not": "Fener'in kume atamasi yok"}
    fener_cluster = int(fcl.iloc[-1])
    panel.s(f"  Fener kumesi (guncel): {fener_cluster}")

    pgc = d.groupby(["pos_group", "own_cluster"])["adj_rating"].mean()

    d["ax"] = d["adj_rating"] * d["minutes_played"]
    tot = d.groupby("player_id").agg(
        ax=("ax", "sum"), dk=("minutes_played", "sum"),
        name=("player_name", "first"), pg=("pos_group", "first")).reset_index()
    tot["genel"] = tot["ax"] / tot["dk"]
    son = (d.sort_values("match_date").groupby("player_id")
           .tail(1)[["player_id", "own_cluster", "season_end"]])
    tot = tot.merge(son, on="player_id", how="left")

    def stilfit(r):
        if r["own_cluster"] != r["own_cluster"] or r["pg"] != r["pg"]:
            return np.nan
        b_own = pgc.get((r["pg"], r["own_cluster"]), np.nan)
        b_fen = pgc.get((r["pg"], fener_cluster), np.nan)
        if b_own != b_own or b_fen != b_fen:
            return np.nan
        return r["genel"] + (b_fen - b_own)

    tot["stilfit_v2"] = tot.apply(stilfit, axis=1)
    m = tot.dropna(subset=["stilfit_v2"])[["player_id", "season_end", "stilfit_v2"]]
    panel.save_metric("player_fit", m)

    # yon testi: kume degistiren oyuncular
    psc = d.groupby(["player_id", "season_end"]).agg(
        ax=("ax", "sum"), dk=("minutes_played", "sum"),
        oc=("own_cluster", lambda x: x.mode().iat[0] if x.notna().any() else np.nan),
        pg=("pos_group", "first"), name=("player_name", "first")).reset_index()
    psc["adj"] = psc["ax"] / psc["dk"]
    psc = psc.sort_values(["player_id", "season_end"])
    prev = psc.groupby("player_id").shift(1)
    maske = (prev["oc"].notna() & psc["oc"].notna() & (prev["oc"] != psc["oc"])
             & (psc["dk"] >= 450) & (prev["dk"] >= 450)
             & (prev["season_end"] == psc["season_end"] - 1))
    dogru = topl = 0
    ornekler = []
    for ix in psc[maske].index:
        r, p_ = psc.loc[ix], prev.loc[ix]
        pred = (pgc.get((r["pg"], r["oc"]), np.nan)
                - pgc.get((r["pg"], p_["oc"]), np.nan))
        real = r["adj"] - p_["adj"]
        if pred == pred and real == real and pred != 0:
            topl += 1
            hit = int(np.sign(pred) == np.sign(real))
            dogru += hit
            if len(ornekler) < 8:
                ornekler.append(f"- {r['name']}: kume {int(p_['oc'])}->{int(r['oc'])} "
                                f"tahmin {pred:+.3f} gercek {real:+.3f} "
                                f"({'DOGRU' if hit else 'yanlis'})")
    lines = ["# WP3.3 player_fit raporu", "",
             "*** SENARYO/ETKILESIM TAHMINI — NEDENSEL DEGIL ***", "",
             f"Fener kumesi: {fener_cluster} | StilFit_v2 kaydedilen oyuncu: {len(m)}",
             ""]
    if topl:
        lines.append(f"Yon testi (kume degistirenler): {dogru}/{topl} dogru isaret "
                     f"(%{100 * dogru / topl:.0f})")
        lines += ornekler
        panel.s(f"  yon testi: {dogru}/{topl} dogru isaret")
    else:
        lines.append("Yon testi: kume degistiren yeterli ornek yok (tam veride artar).")
    panel.write_report("player_fit_report.md", "\n".join(lines))
    return {"ok": True, "not": f"StilFit_v2: {len(m)} oyuncu; yon testi {dogru}/{topl}"}
