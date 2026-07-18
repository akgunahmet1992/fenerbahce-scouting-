"""WP4.3 — dashboard veri ihracı: DB view'ları + v2 paneli →
analytics/output/dashboard_data.json (Artifact dashboard'un TEK veri girdisi;
dashboard'un kendisini Fable yapar).
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analytics import panel  # noqa: E402


def _records(df: pd.DataFrame, n: int) -> list:
    df = df.head(n).copy()
    for c in df.columns:
        if str(df[c].dtype).startswith("datetime"):
            df[c] = df[c].astype(str)
    return json.loads(df.to_json(orient="records", force_ascii=False))


def run(engine, quick: bool = False) -> dict:
    out: dict = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                 "kalite_ekseni": None, "top_players": [], "fener_form": [],
                 "team_styles": [], "recent_matches": []}
    mc_path = panel.OUT / "model_config.json"
    if mc_path.exists():
        mc = json.loads(mc_path.read_text(encoding="utf-8"))
        out["kalite_ekseni"] = (mc.get("kalite_ekseni") or {}).get("ad")

    ps = panel.load_metric("v2_panel")
    if ps is not None and len(ps):
        son = ps[ps["season_end"] == ps["season_end"].max()]
        son = son[son["dk"] >= 450].sort_values("rating_dk", ascending=False)
        # v2.1: rol + rating tarihcesi zenginlestirmesi (yoksa sessizce atla)
        roller = panel.load_metric("roles")
        if roller is not None:
            son_r = roller.sort_values("season_end").groupby("player_id").tail(1)
            son = son.merge(son_r[["player_id", "birincil_rol", "ikincil_rol"]],
                            on="player_id", how="left")
        try:
            prh = pd.read_sql(
                "SELECT h.player_id, h.rating100, h.delta FROM player_rating_history h "
                "JOIN (SELECT player_id, MAX(week_date) mw FROM player_rating_history "
                "GROUP BY player_id) x ON x.player_id = h.player_id AND x.mw = h.week_date",
                engine)
            son = son.merge(prh, on="player_id", how="left")
        except Exception:  # noqa: BLE001
            pass
        kol = [c for c in ("player_id", "name", "pos_group", "lig", "dk",
                           "rating_dk", "rating100", "delta", "birincil_rol",
                           "ikincil_rol", "rating_shrunk", "adj_rating", "rapm90",
                           "mv") if c in son.columns]
        out["top_players"] = _records(son[kol], 50)

    try:
        fener_form = pd.read_sql(
            "SELECT f.* FROM v_player_week_form f WHERE f.team_name LIKE "
            "'%%Fener%%' ORDER BY f.form5 DESC", engine)
        out["fener_form"] = _records(fener_form, 40)
    except Exception:  # noqa: BLE001 — view/veri yoksa bolum bos kalir
        pass
    try:
        out["team_styles"] = _records(
            pd.read_sql("SELECT * FROM v_team_style ORDER BY season_id DESC, "
                        "cluster_no", engine), 200)
    except Exception:  # noqa: BLE001
        pass
    try:
        out["recent_matches"] = _records(
            pd.read_sql("SELECT * FROM v_matches WHERE status='finished' "
                        "ORDER BY match_date DESC LIMIT 30", engine), 30)
    except Exception:  # noqa: BLE001
        pass

    panel.OUT.mkdir(parents=True, exist_ok=True)
    hedef = panel.OUT / "dashboard_data.json"
    hedef.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    eksik = [k for k in ("top_players",) if not out[k]]
    if eksik:
        return {"ok": True, "skipped": True,
                "not": f"JSON yazildi ama bos bolumler var: {eksik} (veri az?)"}
    panel.s(f"  dashboard verisi: {hedef} (top_players={len(out['top_players'])})")
    return {"ok": True, "not": f"JSON: {hedef}"}
