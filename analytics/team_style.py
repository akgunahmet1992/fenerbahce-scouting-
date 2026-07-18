"""WP3.2 — takım stil kümeleri: team_matches sezon agregatları → z-score →
k-means (k=4..6, silhouette ile). Etiketler OTOMATİK-BETİMSEL (merkezin en
belirgin 2 boyutu); elle değiştirmek istersen team_style_clusters.cluster_label
kolonunu UPDATE et — kod ezberlemez, DB'deki etiket geçerlidir.

=== OPUS/SONNET NOTU ===
- Stil kolonları tamamen NULL ise sebep TM_KEY_MAP eksiği olabilir →
  oturum_ciktilari/alan_raporu.json'a bak, match_scraper'daki haritayı düzelt.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402

FEATS = ["possession_pct", "total_shots", "shots_on_target", "corners", "fouls",
         "total_passes", "accurate_passes_pct", "big_chances", "offsides"]
KISA = {"possession_pct": "possession", "total_shots": "sut",
        "shots_on_target": "isabet", "corners": "korner", "fouls": "faul",
        "total_passes": "pas", "accurate_passes_pct": "pas-isabet",
        "big_chances": "buyuk-sans", "offsides": "ofsayt"}


def run(engine, quick: bool = False) -> dict:
    from sklearn.cluster import KMeans
    from sklearn.metrics import silhouette_score
    from sqlalchemy import text

    tm = pd.read_sql(
        "SELECT t.team_id, t." + ", t.".join(FEATS) + ", m.season_id "
        "FROM team_matches t JOIN matches m ON m.match_id = t.match_id "
        "WHERE m.status='finished'", engine)
    if panel.yetersiz(len(tm), 40 if quick else 2000, "team_style: takim-mac"):
        return {"ok": True, "skipped": True, "not": "yetersiz takim-mac"}
    agg = tm.groupby(["team_id", "season_id"])[FEATS].mean().reset_index()
    usable = [c for c in FEATS if agg[c].notna().mean() > 0.5]
    if len(usable) < 3:
        return {"ok": True, "skipped": True,
                "not": f"kullanilabilir stil kolonu az ({usable}) — "
                       "alan_raporu.json + TM_KEY_MAP kontrol edilmeli"}
    X = agg[usable].copy()
    X = (X - X.mean()) / X.std(ddof=0)
    X = X.fillna(0.0)

    best = None
    for k in (4, 5, 6):
        if len(agg) <= k + 2:
            break
        km = KMeans(n_clusters=k, n_init=10, random_state=42).fit(X)
        sil = (silhouette_score(X, km.labels_)
               if len(set(km.labels_)) > 1 else -1.0)
        panel.s(f"  k={k}: silhouette={sil:.3f}")
        if best is None or sil > best[1]:
            best = (km, sil, k)
    if best is None:
        return {"ok": True, "skipped": True, "not": "kumeleme icin takim-sezon az"}
    km, sil, k = best
    agg["cluster_no"] = km.labels_
    centers = pd.DataFrame(km.cluster_centers_, columns=usable)
    labels = {}
    for i, row in centers.iterrows():
        top2 = row.abs().nlargest(2).index
        labels[int(i)] = " / ".join(
            f"{KISA.get(c, c)}{'+' if row[c] > 0 else '-'}" for c in top2)
    agg["cluster_label"] = agg["cluster_no"].map(labels)

    recs = [{"team_id": int(r.team_id), "season_id": int(r.season_id),
             "cluster_no": int(r.cluster_no), "cluster_label": str(r.cluster_label)}
            for r in agg.itertuples()]
    stmt = text("INSERT INTO team_style_clusters (team_id, season_id, cluster_no, "
                "cluster_label) VALUES (:team_id, :season_id, :cluster_no, "
                ":cluster_label) ON DUPLICATE KEY UPDATE "
                "cluster_no=VALUES(cluster_no), cluster_label=VALUES(cluster_label)")
    with engine.begin() as conn:
        conn.execute(stmt, recs)

    isim = pd.read_sql("SELECT team_id, name FROM teams_dim", engine)
    agg = agg.merge(isim, on="team_id", how="left")
    lines = [f"# WP3.2 takim stili raporu — k={k}, silhouette={sil:.3f}", "",
             "Kume merkezleri (z-score):", "```", centers.round(2).to_string(), "```",
             "", "Etiketler (otomatik-betimsel; elle degistirme = DB UPDATE):"]
    for i, lab in labels.items():
        ornek = (agg[agg["cluster_no"] == i]["name"].dropna().head(6).tolist())
        lines.append(f"- kume {i} [{lab}]: {', '.join(map(str, ornek))}")
    lines += ["", "Goz kontrolu: bilinen possession takimlari (City/Barcelona/PSG "
                  "gibi) ayni kumede toplaniyor mu? Degilse Fable'a not dus."]
    panel.write_report("team_style_report.md", "\n".join(lines))
    return {"ok": True, "not": f"k={k} silhouette={sil:.3f} — "
                               "rapor: analytics/output/team_style_report.md"}
