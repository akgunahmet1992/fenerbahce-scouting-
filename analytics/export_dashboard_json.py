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


FOTO_CACHE = panel.ROOT / "cache" / "fotolar"

# Oyuncu görselini SAYFA-İÇİ (aynı-origin, CORS yok) fetch eder; arrayBuffer'ı
# base64'e çevirip döndürür. Sofascore düz requests'i Cloudflare'la 403'ler —
# bu yüzden fotoğraflar da (tüm veri gibi) Playwright tarayıcı context'inden çekilir.
_FOTO_JS = """
async (pid) => {
    try {
        const r = await fetch('https://www.sofascore.com/api/v1/player/' + pid +
            '/image', { headers: { 'Accept': 'image/*' }, credentials: 'include' });
        if (r.status !== 200) return { ok: false, status: r.status };
        const buf = new Uint8Array(await r.arrayBuffer());
        if (buf.length < 500) return { ok: false, status: 'bos' };
        let bin = '';
        for (let i = 0; i < buf.length; i++) bin += String.fromCharCode(buf[i]);
        return { ok: true, b64: btoa(bin) };
    } catch (e) { return { ok: false, status: String(e).slice(0, 40) }; }
}
"""


def _fotolar_indir(ids: set) -> int:
    """cache/fotolar/'da OLMAYAN id'ler için tek Playwright oturumunda görsel
    indir → 56px JPEG. Playwright/PIL yoksa ya da patlarsa sessizce 0 döner
    (panoda baş-harf rozeti gösterilir). İkinci koşu cache sayesinde 0 indirir."""
    FOTO_CACHE.mkdir(parents=True, exist_ok=True)
    eksik = [p for p in ids if not (FOTO_CACHE / f"{p}.jpg").exists()]
    if not eksik:
        return 0
    try:
        import base64
        import io

        from PIL import Image
        from playwright.sync_api import sync_playwright

        from etl.sofascore_scraper import _launch
    except Exception as exc:  # noqa: BLE001 — bagimlilik yoksa foto atla
        panel.s(f"  foto indirilemedi (bagimlilik): {exc}")
        return 0
    inen = 0
    with sync_playwright() as pw:
        browser, page = _launch(pw, False)  # Cloudflare clearance
        try:
            for i, pid in enumerate(eksik, 1):
                try:
                    res = page.evaluate(_FOTO_JS, int(pid))
                    if res.get("ok"):
                        raw = base64.b64decode(res["b64"])
                        im = Image.open(io.BytesIO(raw)).convert("RGB")
                        im.thumbnail((56, 56))
                        im.save(FOTO_CACHE / f"{pid}.jpg", "JPEG", quality=72)
                        inen += 1
                except Exception:  # noqa: BLE001 — tek foto digerlerini durdurmaz
                    pass
                if i % 20 == 0:
                    page.wait_for_timeout(200)
        finally:
            browser.close()
    return inen


def _foto_b64(pid: int):
    """cache'deki görseli data-URI olarak döndürür (yoksa None)."""
    f = FOTO_CACHE / f"{int(pid)}.jpg"
    if f.exists():
        import base64
        return "data:image/jpeg;base64," + base64.b64encode(f.read_bytes()).decode()
    return None


def run(engine, quick: bool = False) -> dict:
    out: dict = {"generated_at": datetime.now().isoformat(timespec="seconds"),
                 "kalite_ekseni": None, "top_players": [],
                 "transfer_hedefleri": [], "fener_form": [],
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
        # v2.2 gelebilirlik + v2.3 attributes
        ul = panel.load_metric("ulasilabilirlik")
        if ul is not None:
            son = son.merge(ul[["player_id", "ulasilabilirlik", "gelebilir"]],
                            on="player_id", how="left")
        attr_df = panel.load_metric("attributes")
        att_map: dict = {}
        if attr_df is not None:
            meta = ("player_id", "season_end", "pos")
            for rec in attr_df.to_dict("records"):
                att_map[int(rec["player_id"])] = {
                    k: v for k, v in rec.items() if k not in meta and v == v}
        if "dob" in son.columns:  # taktik tahtasi + yas filtresi icin
            dob = pd.to_datetime(son["dob"], errors="coerce")
            son["yas"] = ((pd.Timestamp.today() - dob).dt.days / 365.25).round(1)
        kol = [c for c in ("player_id", "name", "pos_group", "lig", "dk", "yas",
                           "rating_dk", "rating100", "delta", "birincil_rol",
                           "ikincil_rol", "ulasilabilirlik", "gelebilir",
                           "rating_shrunk", "adj_rating", "rapm90",
                           "mv") if c in son.columns]
        out["top_players"] = _records(son[kol], 50)
        if "gelebilir" in son.columns:
            out["transfer_hedefleri"] = _records(son[son["gelebilir"] == 1][kol], 30)
        for bolum in ("top_players", "transfer_hedefleri"):
            for r in out.get(bolum) or []:
                r["attributes"] = att_map.get(int(r["player_id"]), {})
        # kucuk oyuncu fotograflari (Playwright ile indir, cache'li, data-URI)
        ids = {int(r["player_id"]) for b in ("top_players", "transfer_hedefleri")
               for r in (out.get(b) or [])}
        inen = _fotolar_indir(ids)  # ilk kosu ~1-2 dk; sonraki kosular cache
        fotolar = {pid: _foto_b64(pid) for pid in ids}
        for bolum in ("top_players", "transfer_hedefleri"):
            for r in out.get(bolum) or []:
                r["foto"] = fotolar.get(int(r["player_id"]))
        n_foto = sum(1 for v in fotolar.values() if v)
        panel.s(f"  foto: {n_foto}/{len(ids)} hazir "
                f"(+{inen} yeni indirildi; cache: cache/fotolar/)")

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
