"""WP2.5 — RAPM (ridge plus-minus): lineups + incidents → segment bazlı
sahada-iken gol farkı → sparse ridge → oyuncu başına 90dk gol-farkı etkisi.

=== OPUS/SONNET NOTU ===
- OYNANABILIR: ALPHA_GRID, MIN_DK_RAPOR. Alpha, 2025 sezonunda YARI-ÖRNEKLEM
  STABILITESIYLE seçilir (hedef sızıntısı yok).
- DEĞİŞMEZ: kaleciler saha sinyalinden HARİÇ (players_dim.position='G');
  tasarım matrisi scipy.sparse; own_goal zaten skor tabelası tarafına yazıldı
  (match_scraper.process_incidents) — tekrar ters çevirme.
- Dakika cetveli yaklaşıktır (uzatma yalnız sıralamada) — RAPM ±2dk gürültüye
  dayanıklı, karmaşıklaştırma.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402
from scouting.common import season_end_year  # noqa: E402

ALPHA_GRID = (1000.0, 3000.0, 10000.0, 30000.0)
MIN_DK_RAPOR = 900    # top-30 goz kontrolu esigi
MIN_DK_METRIK = 600   # metrik (feature) esigi — 2 sezonluk havuzda toplam dakika
GOL_TIPLERI = ("goal", "penalty", "own_goal")
KIRMIZI = ("red_card", "yellow_red")


def _load(engine):
    ms = pd.read_sql("SELECT match_id, season_label, home_team_id, away_team_id "
                     "FROM matches WHERE status='finished'", engine)
    ms["season_end"] = ms["season_label"].map(season_end_year)
    st = pd.read_sql("SELECT match_id, player_id, team_id, is_starter "
                     "FROM player_matches", engine)
    inc = pd.read_sql("SELECT match_id, minute, added_time, incident_type, team_id, "
                      "player_id, related_player_id, rescinded FROM incidents", engine)
    gk = pd.read_sql("SELECT player_id FROM players_dim WHERE position='G'", engine)
    return ms, st, inc, set(gk["player_id"].astype(int))


def _segments_for_match(row, starters: pd.DataFrame, incs: pd.DataFrame) -> list:
    home, away = row["home_team_id"], row["away_team_id"]
    on = {home: set(), away: set()}
    for _, r in starters.iterrows():
        if r["is_starter"] == 1 and r["team_id"] in on:
            on[r["team_id"]].add(int(r["player_id"]))
    if len(on[home]) < 7 or len(on[away]) < 7:
        return []  # bozuk/eksik lineup — bu mactan segment cikarma
    segs, t_prev, gd, son_dk = [], 0.0, 0, 90.0
    evs = incs.sort_values(["minute", "added_time"], na_position="first")
    for _, e in evs.iterrows():
        mnt = e["minute"]
        if mnt != mnt or mnt is None:
            continue
        mnt = float(mnt)
        son_dk = max(son_dk, mnt)
        et = e["incident_type"]
        if et in GOL_TIPLERI:
            if e["team_id"] == home:
                gd += 1
            elif e["team_id"] == away:
                gd -= 1
        elif et == "substitution" or (et in KIRMIZI and e["rescinded"] != 1):
            if mnt > t_prev:
                segs.append((mnt - t_prev, frozenset(on[home]), frozenset(on[away]), gd))
                t_prev, gd = mnt, 0
            tm = e["team_id"]
            if tm in on:
                if et == "substitution":
                    rp = e["related_player_id"]
                    if rp == rp and rp is not None:
                        on[tm].discard(int(rp))
                    pi = e["player_id"]
                    if pi == pi and pi is not None:
                        on[tm].add(int(pi))
                else:  # kirmizi: oyuncu sahadan cikar
                    pi = e["player_id"]
                    if pi == pi and pi is not None:
                        on[tm].discard(int(pi))
    end = max(son_dk, t_prev)
    if end > t_prev:
        segs.append((end - t_prev, frozenset(on[home]), frozenset(on[away]), gd))
    return segs


def _player_minutes(seg: pd.DataFrame) -> dict:
    mins: dict = {}
    for sure, ev, dep in zip(seg["sure"], seg["ev"], seg["dep"]):
        for p in ev | dep:
            mins[p] = mins.get(p, 0.0) + sure
    return mins


def _fit(seg: pd.DataFrame, alpha: float, exclude: set) -> pd.Series:
    from scipy import sparse
    from sklearn.linear_model import Ridge
    players = sorted(({p for s in seg["ev"] for p in s}
                      | {p for s in seg["dep"] for p in s}) - exclude)
    if not players:
        return pd.Series(dtype=float)
    ix = {p: i for i, p in enumerate(players)}
    rows, cols, vals = [], [], []
    for i, (ev, dep) in enumerate(zip(seg["ev"], seg["dep"])):
        for p in ev:
            j = ix.get(p)
            if j is not None:
                rows.append(i), cols.append(j), vals.append(1.0)
        for p in dep:
            j = ix.get(p)
            if j is not None:
                rows.append(i), cols.append(j), vals.append(-1.0)
    X = sparse.csr_matrix((vals, (rows, cols)), shape=(len(seg), len(players)))
    dur = np.maximum(seg["sure"].to_numpy(float), 1.0)
    y = seg["gd"].to_numpy(float) * 90.0 / dur
    mdl = Ridge(alpha=alpha, fit_intercept=True, solver="sparse_cg")
    mdl.fit(X, y, sample_weight=dur / 90.0)
    return pd.Series(mdl.coef_, index=players)


def run(engine, quick: bool = False) -> dict:
    ms, st, inc, gks = _load(engine)
    if panel.yetersiz(len(ms), 20 if quick else 500, "rapm: bitmis mac"):
        return {"ok": True, "skipped": True, "not": "yetersiz mac"}
    st_g = dict(tuple(st.groupby("match_id")))
    inc_g = dict(tuple(inc.groupby("match_id")))
    bos_inc = inc.iloc[0:0]
    seg_rows = []
    for _, row in ms.iterrows():
        mid = row["match_id"]
        stt = st_g.get(mid)
        if stt is None:
            continue
        for sure, ev, dep, gd in _segments_for_match(row, stt, inc_g.get(mid, bos_inc)):
            if sure > 0:
                seg_rows.append({"match_id": mid, "season_end": row["season_end"],
                                 "sure": sure, "ev": ev, "dep": dep, "gd": gd})
    seg = pd.DataFrame(seg_rows)
    if panel.yetersiz(len(seg), 80 if quick else 2000, "rapm: segment"):
        return {"ok": True, "skipped": True, "not": "yetersiz segment"}
    panel.s(f"  {len(seg)} segment ({seg['match_id'].nunique()} mac)")

    # alpha secimi: 2025 sezonu (yoksa hepsi) yari-orneklem stabilitesi
    tune = seg[seg["season_end"] == 2025]
    if len(tune) < 200:
        tune = seg
    rng = np.random.default_rng(42)
    mids = tune["match_id"].unique().copy()
    rng.shuffle(mids)
    half = set(mids[: len(mids) // 2])
    a_df, b_df = tune[tune["match_id"].isin(half)], tune[~tune["match_id"].isin(half)]
    min_yarim_dk = 200 if quick else 450
    best_alpha, best_stab = ALPHA_GRID[1], -9.0
    stab_txt = []
    for alpha in ALPHA_GRID:
        ra, rb = _fit(a_df, alpha, gks), _fit(b_df, alpha, gks)
        ma, mb = _player_minutes(a_df), _player_minutes(b_df)
        ortak = [p for p in ra.index.intersection(rb.index)
                 if ma.get(p, 0) >= min_yarim_dk and mb.get(p, 0) >= min_yarim_dk]
        if len(ortak) < 20:
            stab_txt.append(f"alpha={alpha:g}: ortak oyuncu az ({len(ortak)})")
            continue
        c = float(pd.Series(ra[ortak]).corr(pd.Series(rb[ortak])))
        stab_txt.append(f"alpha={alpha:g}: yari-orneklem r={c:.3f} (n={len(ortak)})")
        if c > best_stab:
            best_alpha, best_stab = alpha, c
    for t in stab_txt:
        panel.s(f"  {t}")

    # KAYAN 2-SEZON HAVUZU (2026-07-20): tek sezonluk fit orneklemi olduruyordu
    # (KAPI'da tune n=1 idi). Her season_end icin o sezon + onceki sezonun
    # segmentleri birlikte fit edilir; metrik buyuk season_end'e yazilir.
    out, havuz_log = [], []
    sezonlar = sorted(int(x) for x in seg["season_end"].dropna().unique())
    for se in sezonlar:
        g = seg[seg["season_end"].isin([se - 1, se])]
        havuz_log.append(f"  {se}: {len(g)} segment ({g['match_id'].nunique()} mac)")
        if len(g) < (50 if quick else 200):
            continue
        r = _fit(g, best_alpha, gks)
        mins = _player_minutes(g)
        for pid, val in r.items():
            out.append({"player_id": int(pid), "season_end": se,
                        "rapm90": float(val), "rapm_dk": mins.get(pid, 0.0)})
    m_rapm = pd.DataFrame(out)
    if m_rapm.empty:
        return {"ok": True, "skipped": True, "not": "hicbir sezonda yeterli segment yok"}
    # metrik esigi: az-dakikali gurultu feature'a girmesin
    m_rapm.loc[m_rapm["rapm_dk"] < MIN_DK_METRIK, "rapm90"] = np.nan
    panel.save_metric("rapm", m_rapm[["player_id", "season_end", "rapm90"]])
    for se in sezonlar:
        n_ok = int(m_rapm[(m_rapm["season_end"] == se)
                          & m_rapm["rapm90"].notna()].shape[0])
        panel.s(f"  sezon {se}: {n_ok} oyuncuda RAPM (dk>={MIN_DK_METRIK})")

    havuz = _fit(seg, best_alpha, gks)
    mins = _player_minutes(seg)
    isim = pd.read_sql("SELECT player_id, name FROM players_dim", engine)
    isim = dict(zip(isim["player_id"].astype(int), isim["name"]))
    top = sorted(((p, v) for p, v in havuz.items() if mins.get(p, 0) >= MIN_DK_RAPOR),
                 key=lambda x: -x[1])[:30]
    lines = ["# WP2.5 RAPM raporu", "",
             f"alpha={best_alpha:g} | yari-orneklem stabilite r={best_stab:.3f} "
             f"(esik 0.5; altindaysa metrik HAM — kapiya girse de supheyle bak)",
             "", f"Fit yontemi: KAYAN 2-SEZON havuzu (metrik esigi {MIN_DK_METRIK} dk).",
             "Havuz buyuklukleri:"] + havuz_log + \
            ["", "Stabilite taramasi:"] + [f"- {t}" for t in stab_txt] + \
            ["", f"TOP-30 (havuz, dk>={MIN_DK_RAPOR} — goz kontrolu: bilinen "
                 "yildizlar ustte mi?):"]
    for p_, v in top:
        lines.append(f"- {isim.get(p_, p_)}: {v:+.3f} /90 (dk={int(mins.get(p_, 0))})")
    panel.write_report("rapm_report.md", "\n".join(lines))
    kabul = best_stab > 0.5
    if not kabul:
        panel.s(f"  ! stabilite {best_stab:.3f} <= 0.5 — RAPM ham; rapor yine yazildi")
    return {"ok": True, "not": f"alpha={best_alpha:g} stabilite={best_stab:.3f} "
                               f"({'kabul' if kabul else 'HAM — dikkat'})"}
