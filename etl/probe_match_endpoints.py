"""WP1.2 — Maç-bazlı Sofascore endpoint'lerini CANLI PROBE et (BLUEPRINT §D/P1).

TAHMİN YOK: hangi endpoint yolu gerçekten çalışıyor, hangi alan adları geliyor,
hepsi bu çalıştırmadan öğrenilir (S1 dersi). Birden fazla aday yol dener,
başarılı olanı raporlar. Bu script'in çıktısı gelmeden `etl/match_scraper.py`
(WP1.3) YAZILMAZ.

Akış:
  1) Bir lig+sezon için maç (event) listesini bulmayı dene (birkaç aday yol).
  2) Bitmiş (finished) bir maç seç.
  3) O maçın lineups / statistics / incidents endpoint'lerini çek.
  4) Ham JSON'un üst-seviye anahtarlarını + örnek bir kaydı raporla.

Ön koşul: python -m playwright install chromium (zaten kurulu olmalı).

Kullanım:
    python etl/probe_match_endpoints.py                # Süper Lig (52), güncel sezon
    python etl/probe_match_endpoints.py --league 17     # Premier League
    python etl/probe_match_endpoints.py --headful       # görünür tarayıcı (debug)
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from etl.sofascore_scraper import _launch, fetch_json, list_seasons  # noqa: E402

OUT_FILE = Path(__file__).resolve().parent / "probe_match_output.md"

# Aday event-listesi yolları (Sofascore hem "last" (oynanmış) hem "next"
# (gelecek) sayfalama kullanır; sayfa 0'dan başlar). Hangisi çalışıyor
# TAHMİN edilmiyor, burada denenip raporlanıyor.
EVENT_LIST_CANDIDATES = [
    "/api/v1/unique-tournament/{tid}/season/{sid}/events/last/0",
    "/api/v1/unique-tournament/{tid}/season/{sid}/events/round/1",
]

DETAIL_CANDIDATES = {
    "lineups": "/api/v1/event/{eid}/lineups",
    "statistics": "/api/v1/event/{eid}/statistics",
    "incidents": "/api/v1/event/{eid}/incidents",
}


def s(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def summarize(data, max_items: int = 1) -> str:
    """JSON'un üst-seviye anahtarlarını + kısa bir örnek gösterir (S1 deseni)."""
    lines = []
    if isinstance(data, dict):
        lines.append(f"  ust-seviye anahtarlar: {list(data.keys())}")
        for k, v in data.items():
            if isinstance(v, list) and v:
                lines.append(f"  '{k}' bir liste, ilk oge anahtarlari: "
                             f"{list(v[0].keys()) if isinstance(v[0], dict) else type(v[0])}")
                lines.append(f"    ornek: {json.dumps(v[0], ensure_ascii=False)[:400]}")
            elif isinstance(v, dict):
                lines.append(f"  '{k}' bir dict, anahtarlari: {list(v.keys())}")
    else:
        lines.append(f"  (dict degil) tip={type(data)}")
    return "\n".join(lines)


def probe_lineups_players(data: dict) -> str:
    """lineups.home/away.players[] içine iner — oyuncu-bazlı maç statları burada
    gömülü olabilir (statistics endpoint sadece takım-seviyesi çıktı verdi)."""
    lines = []
    for side in ("home", "away"):
        players = (data.get(side) or {}).get("players") or []
        lines.append(f"  {side}.players: {len(players)} oyuncu")
        if players:
            p0 = players[0]
            lines.append(f"    ilk oyuncu ust-anahtarlar: {list(p0.keys())}")
            if "statistics" in p0:
                lines.append(f"    p0['statistics'] anahtarlari: {list((p0['statistics'] or {}).keys())}")
            lines.append(f"    ilk oyuncu TAM ORNEK: {json.dumps(p0, ensure_ascii=False)[:1200]}")
        break  # bir taraf yeterli, ikisi de aynı yapı
    return "\n".join(lines)


def probe_incident_types(data: dict) -> str:
    """incidents listesindeki HER FARKLI incidentType'tan bir örnek gösterir
    (ilk kayıt genelde 'period'/FT işareti — gerçek gol/kart/değişiklik farklı)."""
    lines = []
    seen = {}
    for inc in data.get("incidents", []):
        t = inc.get("incidentType", "?")
        if t not in seen:
            seen[t] = inc
    lines.append(f"  bulunan incidentType'lar: {list(seen.keys())}")
    for t, inc in seen.items():
        lines.append(f"  --- ornek '{t}' ---")
        lines.append(f"    anahtarlar: {list(inc.keys())}")
        lines.append(f"    TAM: {json.dumps(inc, ensure_ascii=False)[:600]}")
    return "\n".join(lines)


def find_finished_event(page, tid: int, sid: int, delay: float) -> dict | None:
    """Aday event-listesi yollarını dener, ilk BITMIS maçı döner (ham event dict)."""
    for tmpl in EVENT_LIST_CANDIDATES:
        path = tmpl.format(tid=tid, sid=sid)
        try:
            data = fetch_json(page, path, delay)
        except Exception as exc:  # noqa: BLE001
            s(f"  aday YOL BASARISIZ: {path} -> {exc}")
            continue
        events = data.get("events", [])
        s(f"  aday YOL calisti: {path} -> {len(events)} event")
        finished = [e for e in events if (e.get("status") or {}).get("type") == "finished"]
        if finished:
            s(f"    -> {len(finished)} bitmis mac bulundu, ilki secildi.")
            return finished[0]
        if events:
            s("    -> bitmis mac yok bu yolda, sonraki aday denenecek.")
    return None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--league", type=int, default=52, help="tournament id (varsayilan 52=Super Lig)")
    ap.add_argument("--delay", type=float, default=1.5)
    ap.add_argument("--headful", action="store_true")
    args = ap.parse_args()

    lines = ["# WP1.2 -- Mac-bazli Sofascore endpoint probe raporu\n"]

    with sync_playwright() as pw:
        browser, page = _launch(pw, args.headful)
        try:
            s(f"=== Lig {args.league}: sezon listesi ===")
            seasons = list_seasons(page, args.league, args.delay)
            s(f"  {len(seasons)} sezon bulundu, ilk 3: {seasons[:3]}")
            lines.append(f"Lig {args.league} sezonlari (ilk 3): {seasons[:3]}\n")

            event = None
            for sid, label in seasons[:4]:
                s(f"\n=== Sezon {sid} ({label}) icin event araniyor ===")
                event = find_finished_event(page, args.league, sid, args.delay)
                if event:
                    s(f"  SECILEN MAC: {event.get('id')} -- "
                      f"{(event.get('homeTeam') or {}).get('name')} vs "
                      f"{(event.get('awayTeam') or {}).get('name')}")
                    lines.append(f"## Secilen mac (sezon {label}, id={sid})\n")
                    lines.append(f"```json\n{json.dumps(event, ensure_ascii=False, indent=2)[:1500]}\n```\n")
                    break
            if event is None:
                s("\n!! Hicbir sezonda bitmis mac bulunamadi. Aday yollar (§EVENT_LIST_CANDIDATES)"
                  " tekrar gozden gecirilmeli.")
                lines.append("\n**SONUC: event listesi bulunamadi -- aday yollar yetersiz.**\n")
                OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
                return

            eid = event["id"]
            for name, tmpl in DETAIL_CANDIDATES.items():
                path = tmpl.format(eid=eid)
                s(f"\n=== {name} ({path}) ===")
                lines.append(f"\n## {name}: `{path}`\n")
                try:
                    data = fetch_json(page, path, args.delay)
                    summary = summarize(data)
                    s(summary)
                    lines.append("```\n" + summary + "\n```\n")

                    if name == "lineups":
                        s("\n  --- DERINLESTIRME: lineups.players[] icerigi ---")
                        deep = probe_lineups_players(data)
                        s(deep)
                        lines.append("\n### DERINLESTIRME: ilk oyuncunun tam yapisi\n")
                        lines.append("```\n" + deep + "\n```\n")
                    elif name == "incidents":
                        s("\n  --- DERINLESTIRME: her incidentType'tan bir ornek ---")
                        deep = probe_incident_types(data)
                        s(deep)
                        lines.append("\n### DERINLESTIRME: incidentType ornekleri\n")
                        lines.append("```\n" + deep + "\n```\n")
                except Exception as exc:  # noqa: BLE001
                    s(f"  BASARISIZ: {exc}")
                    lines.append(f"BASARISIZ: {exc}\n")
        finally:
            browser.close()

    OUT_FILE.write_text("\n".join(lines), encoding="utf-8")
    s(f"\nRapor: {OUT_FILE}")
    s("Bu ciktiyi paylas -> WP1.3 (match_scraper.py) gercek alan adlariyla yazilacak.")


if __name__ == "__main__":
    main()
