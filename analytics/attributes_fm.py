"""v2.3 — FM tarzı ATTRIBUTES paneli, 1-100 ölçek (S12C). *** BETİMSEL ***

Her attribute = ilgili stat kombinasyonunun MEVKİ-İÇİ yüzdeliği (per-90
normalize, min dakika filtreli) → 1-100. FM karşılığı = puan/5 (gösterim).
Dürüstlük: yalnız VERİDEN ölçülebilenler üretilir (Liderlik vb. YOK); hız
verisi v1'de yok → Hiz attribute'u sql/014 kolonları dolunca (v3) gelir.
Sofascore'un hazır beşgeni (0-100) "SS_" önekiyle aynen taşınır.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: SAHA_ATTR / GK_ATTR bileşen ağırlıkları (şeffaf; KAPI yok).
- Örnek-doğrulama raporuna göre ayarla: Haaland → Bitiricilik/Hava yüksek,
  Rodri → Pas/Uzun_Pas yüksek, van Dijk → Hava/Ikili yüksek olmalı.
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
SS_MAP = {"attr_attacking": "SS_Hucum", "attr_technical": "SS_Teknik",
          "attr_tactical": "SS_Taktik", "attr_defending": "SS_Savunma",
          "attr_creativity": "SS_Yaraticilik", "attr_gk_saves": "SS_GK_Kurtaris",
          "attr_gk_anticipation": "SS_GK_Sezgi",
          "attr_gk_ball_distribution": "SS_GK_Dagitim",
          "attr_gk_aerial": "SS_GK_Hava"}

# attribute -> [(bilesen kolonu, agirlik)] ; negatif agirlik = tersine (az iyi)
SAHA_ATTR = {
    "Bitiricilik": [("goals_p90", 1.0), ("xg_fark_p90", 1.0), ("sut_isabet", 1.0)],
    "Sut_Hacmi": [("total_shots_p90", 1.0)],
    "Pas": [("accurate_passes_pct", 1.0), ("total_passes_p90", 1.0)],
    "Uzun_Pas": [("accurate_long_balls_p90", 1.0), ("accurate_long_balls_pct", 0.5)],
    "Orta": [("accurate_crosses_p90", 1.0), ("total_crosses_p90", 0.5)],
    "Dribling": [("successful_dribbles_p90", 1.0), ("successful_dribbles_pct", 0.5)],
    "Top_Guvenligi": [("kayip_p90", -1.0)],
    "Vizyon_SansYaratma": [("key_passes_p90", 1.0), ("expected_assists_p90", 1.0),
                           ("big_chances_created_p90", 1.0)],
    "Hava_Topu": [("aerial_duels_won_p90", 1.0), ("aerial_duels_won_pct", 0.5)],
    "Top_Kapma": [("tackles_p90", 1.0), ("interceptions_p90", 1.0)],
    "Presleme_Kazanim": [("ball_recovery_p90", 1.0),
                         ("possession_won_att_third_p90", 0.5)],
    "Ikili_Mucadele": [("total_duels_won_pct", 1.0)],
}
GK_ATTR = {
    "Kurtaris": [("saves_p90", 1.0), ("goals_prevented_p90", 1.5)],
    "Bire_Bir": [("saved_shots_inside_box_p90", 1.0)],
    "Ceza_Sahasi_Hakimiyeti": [("high_claims_p90", 1.0), ("punches_p90", 0.5)],
    "Ayak_Oyunu": [("accurate_goal_kicks_p90", 1.0), ("accurate_passes_pct", 1.0)],
}
P90_BASE = ["goals", "total_shots", "total_passes", "accurate_long_balls",
            "accurate_crosses", "total_crosses", "successful_dribbles",
            "key_passes", "expected_assists", "big_chances_created",
            "aerial_duels_won", "tackles", "interceptions", "ball_recovery",
            "possession_won_att_third", "saves", "goals_prevented",
            "saved_shots_inside_box", "high_claims", "punches",
            "accurate_goal_kicks"]
ORNEKLER = ("Haaland", "Rodri", "van Dijk", "Kane")


def _hazirla(df: pd.DataFrame) -> pd.DataFrame:
    dk = pd.to_numeric(df["minutes_played"], errors="coerce")
    for c in P90_BASE:
        v = (pd.to_numeric(df[c], errors="coerce")
             if c in df.columns else pd.Series(np.nan, index=df.index))
        df[c + "_p90"] = v / dk * 90.0
    g = pd.to_numeric(df.get("goals"), errors="coerce")
    xg = pd.to_numeric(df.get("expected_goals"), errors="coerce")
    ts_ = pd.to_numeric(df.get("total_shots"), errors="coerce")
    st = pd.to_numeric(df.get("shots_on_target"), errors="coerce")
    df["xg_fark_p90"] = (g - xg) / dk * 90.0
    df["sut_isabet"] = np.where(ts_ > 0, st / ts_, np.nan)
    kayip = (pd.to_numeric(df.get("dispossessed"), errors="coerce").fillna(0)
             + pd.to_numeric(df.get("possession_lost"), errors="coerce").fillna(0))
    df["kayip_p90"] = kayip / dk * 90.0
    return df


def _attr_puan(g: pd.DataFrame, tanimlar: dict) -> pd.DataFrame:
    out = {}
    for ad, comps in tanimlar.items():
        zsum = pd.Series(0.0, index=g.index)
        toplam_w = 0.0
        for col, w in comps:
            if col not in g.columns:
                continue
            v = pd.to_numeric(g[col], errors="coerce")
            sd = v.std(ddof=0)
            if not sd or sd == 0 or v.notna().sum() < 10:
                continue
            zsum = zsum + w * ((v - v.mean()) / sd).fillna(0.0)
            toplam_w += abs(w)
        if toplam_w == 0:
            continue
        out[ad] = (zsum.rank(pct=True) * 100).clip(1, 100).round(0)
    return pd.DataFrame(out, index=g.index)


def run(engine, quick: bool = False) -> dict:
    min_dk = 300 if quick else MIN_DK
    df = pd.read_sql(
        f"SELECT * FROM players WHERE minutes_played >= {int(min_dk)}", engine)
    if panel.yetersiz(len(df), 50 if quick else 1000, "attributes_fm: oyuncu-sezon"):
        return {"ok": True, "skipped": True, "not": "yetersiz v1 verisi"}
    df["season_end"] = df["season_label"].map(season_end_year)
    df = df.sort_values("season_end").groupby("sofascore_id").tail(1).copy()
    df = df.rename(columns={"sofascore_id": "player_id"})
    df = _hazirla(df)

    parcalar = []
    for grup in ("D", "M", "F", "G"):
        g = df[df["position"] == grup]
        if len(g) < (10 if quick else 50):
            continue
        ap = _attr_puan(g, GK_ATTR if grup == "G" else SAHA_ATTR)
        if ap.empty:
            continue
        ap["player_id"] = g["player_id"].to_numpy()
        ap["season_end"] = g["season_end"].to_numpy()
        ap["pos"] = grup
        parcalar.append(ap)
    if not parcalar:
        return {"ok": True, "skipped": True, "not": "hic grupta yeterli oyuncu yok"}
    m = pd.concat(parcalar, ignore_index=True)

    ss_cols = [c for c in SS_MAP if c in df.columns]
    if ss_cols:
        ss = df[["player_id"] + ss_cols].rename(columns=SS_MAP)
        m = m.merge(ss, on="player_id", how="left")
    panel.save_metric("attributes", m)

    isim = dict(zip(df["player_id"], df["name"]))
    lines = ["# v2.3 FM-tarzi ATTRIBUTES (1-100 = mevki-ici yuzdelik; BETIMSEL)",
             "", f"olcek: 1-100, FM karsiligi = puan/5 | min dk: {min_dk} | "
                 f"oyuncu: {len(m)}", ""]
    for ornek in ORNEKLER:
        pid = next((p for p, ad in isim.items()
                    if ornek.lower() in str(ad).lower()), None)
        satir = m[m["player_id"] == pid] if pid is not None else m.iloc[0:0]
        if satir.empty:
            lines.append(f"## {ornek}: panelde yok")
            lines.append("")
            continue
        r = satir.iloc[0]
        lines.append(f"## {isim[pid]} ({r['pos']})")
        attrs = [(k, float(v)) for k, v in r.items()
                 if k not in ("player_id", "season_end", "pos") and v == v]
        for k, v in sorted(attrs, key=lambda x: -x[1]):
            lines.append(f"- {k}: {v:.0f}  (FM {max(1, round(v / 5))})")
        lines.append("")
    panel.write_report("attributes_fm_report.md", "\n".join(lines))
    panel.s(f"  {len(m)} oyuncuya attribute paneli uretildi")
    return {"ok": True, "not": f"{len(m)} oyuncu — "
                               "rapor: analytics/output/attributes_fm_report.md"}
