"""v2.1 — FM tarzı rol profilleri (S12B). *** BETİMSEL PROFİL — TAHMİN DEĞİL ***

v1 `players` sezon statlarından (yeniden çekim YOK) per-90 + mevki-içi z-score
çıkarılır; elle tanımlı FM rol prototipleriyle (ball-playing defender, DLP,
poacher...) kosinüs benzerliği → rol başına 0-100 uyum → birincil/ikincil rol.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: PROTOTIPLER ağırlıkları (şeffaf ve elle — tuning serbest, bu
  KAPI'ya tabi bir tahmin metriği DEĞİL). Örnek-doğrulama tablosuna bakarak
  ayarla: van Dijk top_oynayan_stoper'da, Rodri derin_oyun_kurucu'da,
  Haaland golcu_poacher'da üst sıralarda olmalı.
- Veri v1 `players` tablosundan (sezon toplamları); kolon yoksa NaN→0 z-score.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import season_end_year  # noqa: E402

MIN_DK = 900
# per-90'a ÇEVRİLMEYECEK (oran/har zaten) kolonlar:
PER90_HARIC = {"accurate_passes_pct", "rating"}

PROTOTIPLER = {
    "D": {
        "top_oynayan_stoper": {"accurate_long_balls": 2.0, "total_passes": 1.5,
                               "passes_opp_half": 1.0, "accurate_passes_pct": 1.0},
        "stoper": {"aerial_duels_won": 2.0, "clearances": 2.0,
                   "blocked_shots": 1.0, "headed_goals": 0.5},
        "cover_stoper": {"interceptions": 2.0, "ball_recovery": 2.0, "tackles": 1.0},
        "atak_bek": {"total_crosses": 2.0, "accurate_crosses": 1.0,
                     "key_passes": 1.0, "successful_dribbles": 0.5},
    },
    "M": {
        "derin_oyun_kurucu": {"accurate_long_balls": 2.0, "total_passes": 2.0,
                              "accurate_passes_pct": 1.0, "key_passes": 0.5},
        "on_libero_kirici": {"tackles": 2.0, "interceptions": 2.0, "ball_recovery": 1.5},
        "oyun_kurucu_10": {"key_passes": 2.0, "expected_assists": 2.0,
                           "big_chances_created": 1.5},
        "box_to_box": {"ball_recovery": 1.0, "total_shots": 1.0, "tackles": 1.0,
                       "touches": 1.0, "key_passes": 0.5},
        "kanat_orta": {"total_crosses": 2.0, "successful_dribbles": 2.0, "key_passes": 1.0},
    },
    "F": {
        "golcu_poacher": {"expected_goals": 2.0, "shots_inside_box": 2.0, "goals": 1.5},
        "hedef_adam": {"aerial_duels_won": 2.5, "headed_goals": 2.0, "was_fouled": 0.5},
        "sahte_9_kurucu": {"key_passes": 2.0, "expected_assists": 1.5, "total_passes": 1.0},
        "ice_kat_eden_kanat": {"successful_dribbles": 2.0, "total_shots": 1.5,
                               "expected_goals": 1.0},
    },
    "G": {
        "refleks_kaleci": {"saves": 2.0, "goals_prevented": 2.0,
                           "saved_shots_inside_box": 1.0},
        "libero_kaleci": {"runs_out": 2.0, "accurate_passes_pct": 1.5,
                          "accurate_long_balls": 1.0, "high_claims": 0.5},
    },
}
ORNEKLER = [("van Dijk", "D", "top_oynayan_stoper"),
            ("Rodri", "M", "derin_oyun_kurucu"),
            ("Haaland", "F", "golcu_poacher")]


def run(engine, quick: bool = False) -> dict:
    min_dk = 300 if quick else MIN_DK
    df = pd.read_sql(
        f"SELECT * FROM players WHERE minutes_played >= {int(min_dk)}", engine)
    if panel.yetersiz(len(df), 50 if quick else 1000, "roles_fm: oyuncu-sezon"):
        return {"ok": True, "skipped": True, "not": "yetersiz v1 verisi"}
    df["season_end"] = df["season_label"].map(season_end_year)
    df = df.sort_values("season_end").groupby("sofascore_id").tail(1).copy()
    df = df.rename(columns={"sofascore_id": "player_id"})

    tum_feat = sorted({f for grp in PROTOTIPLER.values()
                       for pr in grp.values() for f in pr})
    for f in tum_feat:
        if f not in df.columns:
            df[f] = np.nan
        elif f not in PER90_HARIC:
            df[f] = pd.to_numeric(df[f], errors="coerce") \
                / pd.to_numeric(df["minutes_played"], errors="coerce") * 90.0

    sonuc_rows, rapor_gruplar = [], {}
    for grup, protos in PROTOTIPLER.items():
        g = df[df["position"] == grup].copy()
        if len(g) < (10 if quick else 50):
            continue
        z = {}
        for f in tum_feat:
            v = pd.to_numeric(g[f], errors="coerce")
            sd = v.std(ddof=0)
            z[f] = (v - v.mean()) / sd if sd and sd > 0 else v * 0.0
        zdf = pd.DataFrame(z).fillna(0.0)
        rol_puan = {}
        for rol, w in protos.items():
            feats = [f for f in w if f in zdf.columns]
            W = np.array([w[f] for f in feats], dtype=float)
            Z = zdf[feats].to_numpy(dtype=float)
            zn = np.linalg.norm(Z, axis=1)
            cos = (Z @ W) / (np.linalg.norm(W) * np.where(zn == 0, 1.0, zn))
            rol_puan[rol] = np.where(zn == 0, np.nan, (cos + 1.0) * 50.0)
        rp = pd.DataFrame(rol_puan, index=g.index)
        rapor_gruplar[grup] = (g, rp)
        for ix in g.index:
            roller = rp.loc[ix]
            if roller.isna().all():
                continue
            b = roller.idxmax()
            kalan = roller.drop(b)
            i2 = kalan.idxmax() if kalan.notna().any() else None
            sonuc_rows.append({
                "player_id": int(g.loc[ix, "player_id"]),
                "season_end": g.loc[ix, "season_end"], "pos": grup,
                "birincil_rol": b, "birincil_puan": round(float(roller[b]), 1),
                "ikincil_rol": i2,
                "ikincil_puan": round(float(kalan[i2]), 1) if i2 else None})
    if not sonuc_rows:
        return {"ok": True, "skipped": True, "not": "hic grupta yeterli oyuncu yok"}
    m = pd.DataFrame(sonuc_rows)
    panel.save_metric("roles", m)

    lines = ["# v2.1 FM rol profilleri", "",
             "*** BETIMSEL PROFIL — TAHMIN DEGIL (KAPI'ya tabi degildir) ***", ""]
    for grup, (g, rp) in rapor_gruplar.items():
        for rol in rp.columns:
            top = rp[rol].nlargest(8)
            lines.append(f"## {grup} / {rol} — top 8")
            for ix in top.index:
                lines.append(f"- {g.loc[ix, 'name']}: {rp.loc[ix, rol]:.0f}")
            lines.append("")
    lines.append("## Ornek dogrulama (goz kontrolu — tutmuyorsa PROTOTIPLER'i ayarla)")
    for ad, grup, rol in ORNEKLER:
        if grup not in rapor_gruplar:
            lines.append(f"- {ad}: grup {grup} yok")
            continue
        g, rp = rapor_gruplar[grup]
        hit = g[g["name"].fillna("").str.contains(ad, case=False)]
        if len(hit):
            ix = hit.index[0]
            puan = rp.loc[ix, rol]
            sira = int((rp[rol] > puan).sum()) + 1
            lines.append(f"- {g.loc[ix, 'name']} / {rol}: puan "
                         f"{puan:.0f}, sira {sira}/{int(rp[rol].notna().sum())}")
        else:
            lines.append(f"- {ad}: panelde yok (ligi/sezonu eksik olabilir)")
    panel.write_report("roles_fm_report.md", "\n".join(lines))
    panel.s(f"  {len(m)} oyuncuya rol profili atandi")
    return {"ok": True, "not": f"{len(m)} oyuncu — "
                               "rapor: analytics/output/roles_fm_report.md"}
