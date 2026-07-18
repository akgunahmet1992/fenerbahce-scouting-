"""WP2.4 — mevkiye özel yaş eğrileri: oyuncu-İÇİ ardışık-sezon farkları
(delta metodu — havuz ortalaması survivorship yanlılığı taşır, KULLANMA),
yaş kovalarında ortalama delta → kümülatif eğri → kuadratik fit → zirve yaş.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: kova min örneklem eşikleri. Grup örneklemi yetmezse o grup
  RAPORLANMAZ (§I.2: üst grupta kal) — zorla doldurma.
- Kabul: zirveler ~22-30 bandında ve sıra mantıklı (GK geç, FWD erken).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402


def run(engine, quick: bool = False) -> dict:
    pm = panel.load_player_matches(engine)
    ps = panel.add_age(panel.player_seasons(pm))
    ps = ps[(ps["dk"] >= 450) & ps["rating_dk"].notna() & ps["yas"].notna()].copy()
    nxt = ps[["player_id", "season_end", "rating_dk"]].copy()
    nxt["season_end"] -= 1
    m = ps.merge(nxt, on=["player_id", "season_end"], suffixes=("", "_next"))
    m["delta"] = m["rating_dk_next"] - m["rating_dk"]
    if panel.yetersiz(len(m), 60 if quick else 800, "aging: ardisik sezon cifti"):
        return {"ok": True, "skipped": True, "not": "yetersiz cift"}
    m["yas_i"] = m["yas"].round().astype(int)

    lines = ["# WP2.4 yas egrisi raporu (oyuncu-ici delta metodu)", ""]
    zirveler: dict = {}
    params: dict = {}
    min_grup = 30 if quick else 150
    min_kova = 5 if quick else 20
    for grup, g in m.groupby(m["pos_group"].fillna("?")):
        if grup == "?" or len(g) < min_grup:
            continue
        kova = g.groupby("yas_i").agg(d=("delta", "mean"), n=("delta", "size"))
        kova = kova[kova["n"] >= min_kova]
        if len(kova) < 5:
            continue
        egri = kova["d"].cumsum()
        try:
            a, b, c = np.polyfit(egri.index.to_numpy(float), egri.to_numpy(float), 2)
        except Exception:  # noqa: BLE001
            continue
        zirve = -b / (2 * a) if a < 0 else float("nan")
        zirveler[grup] = round(float(zirve), 1) if zirve == zirve else None
        params[grup] = (float(a), float(b))
        lines.append(f"## {grup}: zirve yas ~ "
                     f"{zirve:.1f}" if zirve == zirve else f"## {grup}: iceri bukey degil")
        lines.append("yas kovasi ort delta (n):")
        for yas_i, row in kova.iterrows():
            lines.append(f"  {yas_i}: {row['d']:+.3f} (n={int(row['n'])})")
        lines.append("")
    if not params:
        return {"ok": True, "skipped": True,
                "not": "hicbir mevki grubunda yeterli kova yok (quick?)"}

    # oyuncu-bazli beklenen gelecek-sezon delta (egri turevi: 2a*yas + b)
    def exp_delta(row):
        pr = params.get(row["pos_group"])
        if not pr or row["yas"] != row["yas"]:
            return np.nan
        return 2 * pr[0] * row["yas"] + pr[1]

    ps["yas_exp_delta"] = ps.apply(exp_delta, axis=1)
    panel.save_metric("aging", ps[["player_id", "season_end", "yas_exp_delta"]])

    uyari = [g for g, z in zirveler.items() if z is not None and not 22 <= z <= 30]
    if uyari:
        lines.append(f"UYARI: zirve 22-30 bandi disinda: {uyari} — literatur ~24-28; "
                     "veri buyuyunce tekrar bak, gerekirse Opus/Sonnet'e incelet.")
    panel.write_report("aging_report.md", "\n".join(lines))
    panel.s(f"  zirveler: {zirveler}")
    return {"ok": True, "not": f"zirveler: {zirveler}"}
