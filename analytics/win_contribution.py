"""WP3.4 — kazanma katkısı senaryo aracı: "X gelir, Y'nin dakikalarını alırsa
sezonluk beklenen puan Δ". RAPM (WP2.5) + Poisson takım modeli (WP3.1) birleşimi.

*** SENARYO TAHMİNİ — NEDENSEL DEĞİL *** (BLUEPRINT §D emri; bu etiketi KALDIRMA)

CLI:
    python analytics/win_contribution.py --in-id 12345 --out-id 67890

=== OPUS/SONNET NOTU ===
- VARSAYIMLAR kodda işaretli: dakika devri = out oyuncusunun son-sezon dk'sı;
  RAPM gol-farkı etkisi yarı yarıya hücum/savunma paylaştırılır.
- Oyuncu-bazlı KazanmaKatkisi metriği (m_win_contrib.csv): rapm90 × sezon dk
  × puan/GD eğimi — S15 raporunda yan kolon.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from analytics.team_model import _probs  # noqa: E402

N_MAC = 34


def _points_per_gd(engine) -> float:
    """Takım-sezon puanı ~ gol farkı doğrusal eğimi (veriden; puan/GD)."""
    ms = pd.read_sql("SELECT tournament_id, season_label, home_team_id, away_team_id, "
                     "home_score, away_score FROM matches WHERE status='finished' "
                     "AND home_score IS NOT NULL", engine)
    rows = []
    for r in ms.itertuples():
        hp = 3 if r.home_score > r.away_score else (1 if r.home_score == r.away_score else 0)
        ap = 3 if r.away_score > r.home_score else (1 if r.home_score == r.away_score else 0)
        rows.append((r.tournament_id, r.season_label, r.home_team_id,
                     r.home_score - r.away_score, hp))
        rows.append((r.tournament_id, r.season_label, r.away_team_id,
                     r.away_score - r.home_score, ap))
    df = pd.DataFrame(rows, columns=["lig", "sezon", "takim", "gd", "puan"])
    agg = df.groupby(["lig", "sezon", "takim"])[["gd", "puan"]].sum()
    if len(agg) < 20:
        return 0.65  # VARSAYIM: literatur-tipik puan/GD (veri az — tam kosuda hesaplanir)
    return float(np.polyfit(agg["gd"].to_numpy(float), agg["puan"].to_numpy(float), 1)[0])


def _fener(engine):
    f = pd.read_sql("SELECT team_id, name FROM teams_dim WHERE name LIKE '%%Fener%%'",
                    engine)  # pandas read_sql yolunda LIKE daima %% (S12 dersi)
    return (int(f["team_id"].iloc[0]), str(f["name"].iloc[0])) if len(f) else (None, None)


def _beklenen_puan(mu_f: float, mu_a: float) -> float:
    p1, px, _ = _probs(mu_f, mu_a)
    return N_MAC * (3 * p1 + px)


def senaryo(engine, in_id: int, out_id: int) -> dict:
    rapm = panel.load_metric("rapm")
    if rapm is None:
        raise RuntimeError("m_rapm.csv yok — once S8 (rapm) kosulmali")
    son = (rapm.dropna(subset=["rapm90"]).sort_values("season_end")
           .groupby("player_id").tail(1).set_index("player_id")["rapm90"])
    for pid in (in_id, out_id):
        if pid not in son.index:
            raise RuntimeError(f"oyuncu {pid} icin RAPM yok (dk<900 olabilir)")
    delta90 = float(son[in_id] - son[out_id])
    ps = panel.load_metric("v2_panel")
    devir_dk = 2000.0  # VARSAYIM (panel yoksa)
    if ps is not None and "dk" in ps.columns:
        dk = (ps.sort_values("season_end").groupby("player_id").tail(1)
              .set_index("player_id")["dk"])
        devir_dk = float(dk.get(out_id, devir_dk))
    delta_per_mac = delta90 * (devir_dk / N_MAC) / 90.0

    mu_f, mu_a = 1.35, 1.35  # VARSAYIM: team_strengths yoksa lig-tipik ortalama
    fid, _ = _fener(engine)
    ts = panel.OUT / "team_strengths.csv"
    if fid is not None and ts.exists():
        df = pd.read_csv(ts)
        r = df[df["team_id"] == fid]
        if len(r):
            r = r.iloc[0]
            mu_f = float(np.exp(r["sabit"] + r["atak"]))     # ortalama rakibe atilan
            mu_a = float(np.exp(r["sabit"] + r["savunma"]))  # ortalama rakipten yenilen
    p0 = _beklenen_puan(mu_f, mu_a)
    p1_ = _beklenen_puan(mu_f + delta_per_mac / 2.0,
                         max(mu_a - delta_per_mac / 2.0, 0.05))
    return {"in_id": in_id, "out_id": out_id, "delta_rapm90": delta90,
            "devir_dk": devir_dk, "baz_puan": p0, "yeni_puan": p1_,
            "puan_delta": p1_ - p0}


def run(engine, quick: bool = False) -> dict:
    rapm = panel.load_metric("rapm")
    if rapm is None or rapm["rapm90"].notna().sum() < (10 if quick else 100):
        return {"ok": True, "skipped": True,
                "not": "RAPM metrigi yok/az — S8 sonrasi tekrar"}
    ppg = _points_per_gd(engine)
    panel.s(f"  puan/GD egimi: {ppg:.3f}")

    # oyuncu-bazli KazanmaKatkisi metrigi (rapor yan kolonu)
    ps = panel.load_metric("v2_panel")
    if ps is not None and "dk" in ps.columns:
        m = rapm.merge(ps[["player_id", "season_end", "dk"]],
                       on=["player_id", "season_end"], how="left")
        m["puan_katkisi"] = m["rapm90"] * (m["dk"].fillna(0) / 90.0) * ppg
        panel.save_metric("win_contrib",
                          m.dropna(subset=["puan_katkisi"])[
                              ["player_id", "season_end", "puan_katkisi"]])

    # demo senaryolar: Fener'in dusuk-RAPM oyuncusu cikar, aday girer
    lines = ["# WP3.4 kazanma katkisi raporu", "",
             "*** SENARYO TAHMINI — NEDENSEL DEGIL ***", "",
             f"puan/GD egimi (veriden): {ppg:.3f}", ""]
    fid, fadi = _fener(engine)
    if fid is None:
        lines.append("Fenerbahce teams_dim'de yok — demo senaryolar atlandi.")
        panel.write_report("win_contribution_report.md", "\n".join(lines))
        return {"ok": True, "not": "metrik yazildi; Fener bulunamadi, demo yok"}
    kadro = pd.read_sql(
        "SELECT DISTINCT pm.player_id FROM player_matches pm "
        "JOIN matches m ON m.match_id=pm.match_id "
        "WHERE pm.team_id=%(f)s ORDER BY pm.player_id", engine, params={"f": fid})
    isim_df = pd.read_sql("SELECT player_id, name FROM players_dim", engine)
    isim = dict(zip(isim_df["player_id"].astype(int), isim_df["name"]))
    son = (rapm.dropna(subset=["rapm90"]).sort_values("season_end")
           .groupby("player_id").tail(1).set_index("player_id")["rapm90"])
    f_ids = [p for p in kadro["player_id"].astype(int) if p in son.index]
    dis = son.drop(index=[p for p in f_ids if p in son.index], errors="ignore")
    # v2.2: aday havuzunu GELEBILIR oyuncularla sinirla (Haaland senaryosu yerine
    # gercekci hedef senaryosu)
    ul = panel.load_metric("ulasilabilirlik")
    if ul is not None:
        gel_ids = set(ul[ul["gelebilir"] == 1]["player_id"].astype(int))
        dis_gel = dis[dis.index.isin(gel_ids)]
        if len(dis_gel) >= 3:
            dis = dis_gel
            lines.append("(aday havuzu: yalniz GELEBILIR oyuncular — v2.2 filtresi)")
    if not f_ids or len(dis) < 2:
        lines.append("Demo icin yeterli RAPM'li oyuncu yok (quick olabilir).")
    else:
        out_p = min(f_ids, key=lambda p: son[p])          # Fener'in dusuk-RAPM'i
        girenler = list(dis.nlargest(2).index) + list(dis.nsmallest(1).index)
        lines.append(f"Cikan (dusuk RAPM, {fadi}): {isim.get(out_p, out_p)}")
        lines.append("")
        lines.append("| giren | RAPM delta/90 | beklenen puan delta |")
        lines.append("|---|---|---|")
        for g in girenler:
            try:
                sc = senaryo(engine, int(g), int(out_p))
                lines.append(f"| {isim.get(int(g), g)} | {sc['delta_rapm90']:+.3f} | "
                             f"{sc['puan_delta']:+.2f} |")
            except Exception as exc:  # noqa: BLE001
                lines.append(f"| {isim.get(int(g), g)} | hata: {exc} | - |")
        lines += ["", "Beklenti: yildiz transferi pozitif, dusus oyuncusu negatif "
                      "delta vermeli (kabul kriteri — Fable kontrol eder)."]
    panel.write_report("win_contribution_report.md", "\n".join(lines))
    return {"ok": True, "not": "rapor: analytics/output/win_contribution_report.md"}


def main() -> None:
    ap = argparse.ArgumentParser(description="Kazanma katkisi senaryosu "
                                             "(SENARYO TAHMINI — NEDENSEL DEGIL)")
    ap.add_argument("--in-id", type=int, required=True, help="gelen oyuncu player_id")
    ap.add_argument("--out-id", type=int, required=True, help="giden oyuncu player_id")
    args = ap.parse_args()
    from db import get_engine
    sc = senaryo(get_engine(), args.in_id, args.out_id)
    for k, v in sc.items():
        panel.s(f"  {k}: {v}")


if __name__ == "__main__":
    main()
