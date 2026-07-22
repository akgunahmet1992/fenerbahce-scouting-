"""TEK KOMUT — BLUEPRINT P1→P4'ü (WP1.3 → WP4.3) baştan sona koşan orkestra.

Aşamalar S0..S16 sırayla koşar; bitenler tek_komut_state.json'a işaretlenir,
tekrar koşuda atlanır. Maç çekimi (S2) ayrıca DB-seviyesi checkpoint kullanır:
Ctrl+C güvenli, AYNI komut kaldığı yerden sürer. Tüm konsol çıktısı ayrıca
oturum_ciktilari/tek_komut_<zaman>.log dosyasına yazılır.

Kullanım (runbook: BUYUK_PLAN.md):
    python tek_komut.py --liste            # aşamalar + durum
    python tek_komut.py --quick            # İLK KOŞU BU: Süper Lig, 30 maç, tüm aşamalar
    python tek_komut.py                    # TAM koşu (16 lig x 3 sezon); kurulum
                                           # BİTTİYSE otomatik GÜNCELLEME modu:
                                           # delta çekim + tüm analitik/rapor tazeleme
    python tek_komut.py --sadece-lig 52,17 # çekimi gecelere bölmek için
    python tek_komut.py --stage S8         # tek aşamayı zorla yeniden koş
    python tek_komut.py --from S4          # S4'ten itibaren (öncekiler atlanır)
    python tek_komut.py --haftalik         # pazartesi delta koşusu (S2 --since 8 + raporlar)
    python tek_komut.py --reset            # aşama durumunu sıfırla

=== OPUS/SONNET NOTU ===
- Bir aşama patlarsa oturum_ciktilari/HATA_S<no>.txt üretilir; içindeki hazır
  talimatı izle. Düzeltme ilgili MODÜLDE yapılır (MODUL_MAP), bu dosyada değil.
- Aşama sözleşmesi: her analytics modülü run(engine, quick=False) -> dict
  {"ok": bool, "skipped": bool, "not": str} sağlar. Bunu bozma.
- S2 hatalarında önce AYNI komutu tekrar çalıştır (geçici ağ hataları
  checkpoint sayesinde kendiliğinden kapanır).
"""
from __future__ import annotations

import argparse
import importlib
import importlib.util
import json
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "oturum_ciktilari"
STATE_FILE = ROOT / "tek_komut_state.json"
HAFTALIK_ASAMALAR = ["S0", "S2", "S3", "S6", "S12B", "S12C", "S13B",
                     "S14", "S14B", "S15", "S16"]


def p(t="") -> None:
    print(str(t).encode("ascii", "replace").decode())


class _Tee:
    """stdout/stderr'i hem konsola hem log dosyasına yazar."""

    def __init__(self, stream, fh):
        self.stream, self.fh = stream, fh

    def write(self, data):
        try:
            self.stream.write(data)
        except UnicodeEncodeError:
            self.stream.write(str(data).encode("ascii", "replace").decode())
        try:
            self.fh.write(data)
        except Exception:  # noqa: BLE001 — log yazımı koşuyu düşürmesin
            pass

    def flush(self):
        for x in (self.stream, self.fh):
            try:
                x.flush()
            except Exception:  # noqa: BLE001
                pass


@dataclass
class Cfg:
    leagues: list = field(default_factory=list)
    season_backs: list = field(default_factory=lambda: [0, 1, 2])
    since: object = None
    limit: object = None
    delay: float = 2.0
    quick: bool = False
    headful: bool = False
    mode: str = "tam"


def _engine():
    from db import get_engine
    return get_engine()


# ================================================================ aşamalar

def s0_ortam(cfg: Cfg):
    pkgs = [("sklearn", "scikit-learn"), ("scipy", "scipy"), ("pandas", "pandas"),
            ("yaml", "PyYAML"), ("playwright", "playwright"),
            ("matplotlib", "matplotlib"), ("openpyxl", "openpyxl")]
    for mod, pipn in pkgs:
        if importlib.util.find_spec(mod) is None:
            p(f"  paket eksik: {pipn} -> pip ile kuruluyor...")
            rc = subprocess.run([sys.executable, "-m", "pip", "install", pipn]).returncode
            if rc != 0:
                raise RuntimeError(
                    f"pip install {pipn} basarisiz (rc={rc}). Elle kur: "
                    f".\\.venv\\Scripts\\python.exe -m pip install {pipn}")
    from db import apply_schema, check_connection, get_engine
    apply_schema()   # sql/*.sql sirali + idempotent (010 sema, 011 yama, 012 view)
    check_connection()
    from sqlalchemy import text
    eng = get_engine()
    with eng.connect() as c:
        for t in ("matches", "team_matches", "player_matches", "incidents",
                  "players_dim", "teams_dim", "leagues_dim",
                  "player_week_form", "team_style_clusters"):
            c.execute(text(f"SELECT 1 FROM {t} LIMIT 1"))
    p("  ortam tamam: paketler + DB baglantisi + sema (010+011+012)")


def s1_probe(cfg: Cfg):
    """Canlı alan probe'u: 1 bitmiş maç çek, alan envanterini doğrula.
    Anayasa 'alan adı tahmin etme' kuralının otomatik hali."""
    from playwright.sync_api import sync_playwright

    from etl import match_scraper as ms
    eng = _engine()
    env = ms.Envanter()
    with sync_playwright() as pw:
        browser, page = ms._launch(pw, cfg.headful)
        try:
            res = ms.run_league(page, eng, cfg.leagues[0], 0, None, 1, cfg.delay, env)
        finally:
            browser.close()
    path = env.yaz()
    rap = env.rapor()
    if not res.get("islenen"):
        raise RuntimeError("S1: hic mac islenemedi — ag/Cloudflare olabilir; "
                           "tekrar dene ya da --headful ile gozle")
    p(f"  alan envanteri yazildi: {path}")
    p(f"  takim anahtari: {len(rap['takim_anahtarlari'])}, "
      f"oyuncu anahtari: {len(rap['oyuncu_anahtarlari'])}")
    gorulmedi = rap["haritada_var_ama_hic_gorulmedi"]
    if gorulmedi["takim"] or gorulmedi["oyuncu"]:
        p("  UYARI — haritada olup bu macta gorulmeyen anahtarlar (ADAY'lar yanlis olabilir):")
        p(f"    takim : {gorulmedi['takim']}")
        p(f"    oyuncu: {gorulmedi['oyuncu']}")
        p("  Tam kosu sonrasi da bos kalirlarsa Opus/Sonnet'e su talimati ver:")
        p("  'oturum_ciktilari/alan_raporu.json'daki gercek anahtar adlarina bakip")
        p("   etl/match_scraper.py TM_KEY_MAP / PM_STAT_MAP ADAY girdilerini duzelt'")
    kritik = [f"oyuncu:{k}" for k in ("rating", "minutesPlayed", "totalPass")
              if k not in rap["oyuncu_anahtarlari"]]
    if "ballPossession" not in rap["takim_anahtarlari"]:
        kritik.append("takim:ballPossession")
    if kritik:
        raise RuntimeError(f"S1 KRITIK alan eksik: {kritik} — alan_raporu.json'u incele")


def s2_cekim(cfg: Cfg):
    from playwright.sync_api import sync_playwright

    from etl import match_scraper as ms
    eng = _engine()
    env = ms.Envanter()
    ozet, hata = [], 0
    with sync_playwright() as pw:
        browser, page = ms._launch(pw, cfg.headful)
        try:
            for i, tid in enumerate(cfg.leagues):
                if i > 0:
                    ms.refresh_clearance(page)
                for sb in cfg.season_backs:
                    try:
                        r = ms.run_league(page, eng, tid, sb, cfg.since, cfg.limit,
                                          cfg.delay, env)
                        ozet.append(r)
                        hata += r.get("hata", 0)
                    except KeyboardInterrupt:
                        raise
                    except Exception as exc:  # noqa: BLE001 — bir lig digerini durdurmasin
                        hata += 1
                        ozet.append({"tid": tid, "season_back": sb, "ok": False,
                                     "events": 0, "islenen": 0, "hata": 1,
                                     "not": str(exc)[:150]})
                        p(f"  !! lig {tid} sb={sb} atlandi: {exc}")
        finally:
            browser.close()
    env.yaz()
    p("\n  --- CEKIM OZETI ---")
    for r in ozet:
        p(f"  lig {r.get('tid'):>4} sb{r.get('season_back')} "
          f"{str(r.get('label', '?')):>6}: event={r.get('events', 0):>4} "
          f"islenen={r.get('islenen', 0):>4} hata={r.get('hata', '-')}")
    islenen = sum(r.get("islenen", 0) for r in ozet)
    if hata:
        p(f"  ! {hata} gecici hata. AYNI komut tekrar kosulunca yalniz eksikler denenir.")
        if islenen and hata / max(islenen, 1) > 0.05:
            raise RuntimeError(
                f"S2 hata orani yuksek ({hata}/{islenen}) — once ayni komutla tekrar "
                "dene; israr ederse HATA_S2.txt'yi Opus/Sonnet'e ver")
        return "nomark"  # bitmis sayilmaz -> sonraki kosu eksikleri kapatir


def s3_kalite(cfg: Cfg):
    from etl.data_quality import check_match_tables
    problems = check_match_tables(_engine(), quick=cfg.quick)
    if problems:
        raise RuntimeError("S3 veri kalitesi: " + " | ".join(problems))


def _mod(modpath: str):
    """Analytics/rapor modülü aşaması: run(engine, quick=...) sözleşmesi."""
    def fn(cfg: Cfg):
        mod = importlib.import_module(modpath)
        res = mod.run(_engine(), quick=cfg.quick) or {}
        if res.get("skipped"):
            p(f"  ~ atlandi: {res.get('not', '')}")
            return "nomark"
        if not res.get("ok", True):
            raise RuntimeError(res.get("not", "asama kabul kontrolu gecemedi"))
        if res.get("not"):
            p(f"  {res['not']}")
    return fn


def _mod_soft(modpath: str):
    """BETİMSEL ek modül aşaması (v2.1 roller/rating): hata koşuyu DURDURMAZ —
    traceback HATA dosyasına yazılır, uyarı basılır, akış devam eder."""
    base = _mod(modpath)

    def fn(cfg: Cfg):
        try:
            return base(cfg)
        except KeyboardInterrupt:
            raise
        except Exception:  # noqa: BLE001 — betimsel modul cekirdegi bloklamasin
            tb = traceback.format_exc()
            p(tb)
            OUT.mkdir(exist_ok=True)
            ad = modpath.split(".")[-1]
            (OUT / f"HATA_{ad}.txt").write_text(tb, encoding="utf-8")
            p(f"  ! {modpath} YUMUSAK hata — kosu DEVAM ediyor (betimsel ek modul).")
            p(f"    Duzeltme: oturum_ciktilari/HATA_{ad}.txt'yi Opus/Sonnet'e ver.")
            return "nomark"
    return fn


STAGES = [
    ("S0", "ortam + paketler + sema", s0_ortam),
    ("S1", "canli alan probe (1 mac)", s1_probe),
    ("S2", "mac cekimi (lig x sezon, checkpoint'li)", s2_cekim),
    ("S3", "veri kalite kontrolleri", s3_kalite),
    ("S4", "WP2.1 empirical-Bayes shrink", _mod("analytics.shrunk_metrics")),
    ("S5", "WP2.2 lig koprusu (ridge)", _mod("analytics.league_bridge")),
    ("S6", "WP2.3 rakip duzeltme + form", _mod("analytics.opponent_adjust")),
    ("S7", "WP2.4 yas egrileri", _mod("analytics.aging")),
    ("S8", "WP2.5 RAPM", _mod("analytics.rapm")),
    ("S9", "WP2.6 KAPI validate_v2", _mod("analytics.validate_v2")),
    ("S10", "WP3.1 Poisson takim modeli", _mod("analytics.team_model")),
    ("S11", "WP3.2 takim stil kumeleri", _mod("analytics.team_style")),
    ("S12", "WP3.3 oyuncu-stil uyumu", _mod("analytics.player_fit")),
    ("S12B", "v2.1 FM rol profilleri (betimsel)", _mod_soft("analytics.roles_fm")),
    ("S12C", "v2.3 FM attributes 1-100 (betimsel)", _mod_soft("analytics.attributes_fm")),
    ("S13", "WP3.4 kazanma katkisi (senaryo)", _mod("analytics.win_contribution")),
    ("S13B", "v2.2 gelebilirlik filtresi (betimsel)", _mod_soft("analytics.ulasilabilirlik")),
    ("S14", "WP4.1 haftalik form snapshot", _mod("analytics.week_form")),
    ("S14B", "v2.1 FIFA-tarzi rating tarihcesi", _mod_soft("analytics.rating_tracker")),
    ("S15", "WP4.2 scout report v2 + PDF", _mod("scouting.scout_report_v2")),
    ("S16", "WP4.3 dashboard JSON (view'lar S0'da)", _mod("analytics.export_dashboard_json")),
]
STAGE_IDS = [sid for sid, _, _ in STAGES]
MODUL_MAP = {
    "S0": "db.py / paket kurulumu", "S1": "etl/match_scraper.py (alan haritalari)",
    "S2": "etl/match_scraper.py", "S3": "etl/data_quality.py (check_match_tables)",
    "S4": "analytics/shrunk_metrics.py", "S5": "analytics/league_bridge.py",
    "S6": "analytics/opponent_adjust.py", "S7": "analytics/aging.py",
    "S8": "analytics/rapm.py", "S9": "analytics/validate_v2.py",
    "S10": "analytics/team_model.py", "S11": "analytics/team_style.py",
    "S12": "analytics/player_fit.py", "S12B": "analytics/roles_fm.py",
    "S12C": "analytics/attributes_fm.py",
    "S13": "analytics/win_contribution.py",
    "S13B": "analytics/ulasilabilirlik.py",
    "S14": "analytics/week_form.py", "S14B": "analytics/rating_tracker.py",
    "S15": "scouting/scout_report_v2.py",
    "S16": "analytics/export_dashboard_json.py",
}


# ================================================================ durum + hata

def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"done": {}}


def save_state(state: dict) -> None:
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False),
                          encoding="utf-8")


def write_hata(sid: str, title: str, tb: str, cfg: Cfg) -> Path:
    OUT.mkdir(exist_ok=True)
    quick_flag = " --quick" if cfg.quick else ""
    body = f"""=== HATA RAPORU: {sid} — {title} ===
zaman : {datetime.now().isoformat(timespec='seconds')}
mod   : {cfg.mode} | ligler={cfg.leagues} | season_backs={cfg.season_backs} | limit={cfg.limit}
modul : {MODUL_MAP.get(sid, '?')}

--- TRACEBACK ---
{tb}

--- OPUS/SONNET'E YAPISTIRILACAK TALIMAT ---
Fenerbahce scouting projesi: C:\\Users\\akgun\\Documents\\Python\\fenerbahce-scouting
tek_komut.py kosusunda {sid} ({title}) asamasi yukaridaki traceback ile durdu.
GOREV: {MODUL_MAP.get(sid, '?')} dosyasini bu hataya gore duzelt. KURALLAR:
- Temporal split bozulamaz: 2024->2025 ogren/tune, 2025->2026 SADECE test.
- Hedef degisken daima dis gercek (gelecek sezon rating'i); kendi uretilen skor asla.
- Konsol print'leri ASCII-guvenli kalir (s()/p() helper).
- Ridge/RAPM tasarim matrisleri scipy.sparse kalir (dense'e cevirme).
- SU DOSYALARA DOKUNMA: etl/sofascore_scraper.py, db.py, scouting/scout_report.py.
- Alan adi hatasiysa (KeyError/bos kolon): oturum_ciktilari/alan_raporu.json'daki
  GERCEK anahtar adlarini kullan, TAHMIN ETME.
Duzeltince kullaniciya su komutu ver:
  .\\.venv\\Scripts\\python.exe tek_komut.py --stage {sid}{quick_flag}
"""
    f = OUT / f"HATA_{sid}.txt"
    f.write_text(body, encoding="utf-8")
    return f


# ================================================================ main

def _leagues_from_config() -> list[int]:
    import yaml
    cfg = yaml.safe_load((ROOT / "config" / "sofascore_leagues.yaml")
                         .read_text(encoding="utf-8"))
    return [lg["tournament_id"] for lg in cfg.get("leagues", [])]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--liste", action="store_true", help="asamalari + durumu goster")
    ap.add_argument("--quick", action="store_true",
                    help="hizli uctan-uca test: Super Lig, guncel sezon, 30 mac")
    ap.add_argument("--haftalik", action="store_true",
                    help="delta modu: S2 --since 8 + kalite + form + raporlar")
    ap.add_argument("--sadece-lig", help="virgullu tournament id (cekimi bolmek icin)")
    ap.add_argument("--stage", help="tek asamayi zorla kos (or. S8)")
    ap.add_argument("--from", dest="from_stage", help="bu asamadan itibaren kos")
    ap.add_argument("--since", type=int, help="S2 icin: son N gunun maclari")
    ap.add_argument("--limit", type=int, help="S2 icin: lig-sezon basina en fazla N mac")
    ap.add_argument("--delay", type=float, default=2.0)
    ap.add_argument("--headful", action="store_true")
    ap.add_argument("--reset", action="store_true", help="asama durumunu sifirla ve cik")
    args = ap.parse_args()

    if args.reset:
        STATE_FILE.unlink(missing_ok=True)
        p("Asama durumu sifirlandi (DB checkpoint'leri DURUYOR — cekim kaybolmaz).")
        return

    state = load_state()
    mode = "quick" if args.quick else ("haftalik" if args.haftalik else "tam")

    if args.liste:
        done = state.get("done", {}).get(mode, {})
        p(f"=== ASAMALAR (mod: {mode}) ===")
        for sid, title, _ in STAGES:
            mark = "x" if sid in done else " "
            extra = f"  ({done[sid]})" if sid in done else ""
            p(f"  [{mark}] {sid:<4} {title}{extra}")
        return

    # --- konfig ---
    if args.quick:
        cfg = Cfg(leagues=[52], season_backs=[0], limit=args.limit or 30,
                  since=args.since, delay=args.delay, quick=True,
                  headful=args.headful, mode=mode)
    else:
        leagues = ([int(x) for x in args.sadece_lig.split(",")]
                   if args.sadece_lig else _leagues_from_config())
        sb = [0] if args.haftalik else [0, 1, 2]
        cfg = Cfg(leagues=leagues, season_backs=sb,
                  since=8 if args.haftalik and not args.since else args.since,
                  limit=args.limit, delay=args.delay, quick=False,
                  headful=args.headful, mode=mode)

    # --- log tee ---
    OUT.mkdir(exist_ok=True)
    logf = open(OUT / f"tek_komut_{datetime.now():%Y%m%d_%H%M%S}.log",
                "w", encoding="utf-8")
    sys.stdout = _Tee(sys.stdout, logf)
    sys.stderr = _Tee(sys.stderr, logf)

    # --- asama secimi ---
    done = state.setdefault("done", {}).setdefault(mode, {})
    stages = list(STAGES)
    forced: set = set()
    # TEK KOMUT felsefesi: tam kurulum bittiyse ciplak komut GUNCELLEME kosusudur
    # (delta cekim + TUM analitik/rapor tazeleme, v2.1 S12B/S14B dahil).
    core_ids = [s_ for s_, _, _ in STAGES if len(s_) <= 3]  # S12B/S12C/S13B/S14B haric
    if (mode == "tam" and not args.stage and not args.from_stage
            and all(s_ in done for s_ in core_ids)):
        if not cfg.since:
            cfg.since = 8
        cfg.season_backs = [0]
        stages = [st for st in stages if st[0] != "S1"]  # canli probe gereksiz
        forced = {st[0] for st in stages}
        p(f">>> Tam kurulum tamamlanmis -> GUNCELLEME MODU: son {cfg.since} gunun "
          "maclari (delta) + tum analitik/rapor tazeleme (S12B/S14B dahil)")
    if args.haftalik:
        stages = [st for st in stages if st[0] in HAFTALIK_ASAMALAR]
        forced = set(HAFTALIK_ASAMALAR)  # haftalik kosuda durum atlamasi yok
    if args.stage:
        sid = args.stage.upper()
        if sid not in STAGE_IDS:
            sys.exit(f"Bilinmeyen asama: {sid} (S0..S16)")
        stages = [st for st in stages if st[0] == sid]
        forced.add(sid)
    if args.from_stage:
        fid = args.from_stage.upper()
        if fid not in STAGE_IDS:
            sys.exit(f"Bilinmeyen asama: {fid}")
        idx = next(i for i, st in enumerate(stages) if st[0] == fid)
        stages = stages[idx:]
        forced |= {st[0] for st in stages}

    p(f"=== TEK KOMUT | mod: {mode} | ligler: {cfg.leagues} | "
      f"sezonlar geriye: {cfg.season_backs} | limit: {cfg.limit} ===")
    t0 = time.time()
    for sid, title, fn in stages:
        if sid in done and sid not in forced:
            p(f"\n>>> {sid} atlandi (tamamlanmis — zorlamak icin --stage {sid})")
            continue
        p(f"\n{'=' * 66}\n>>> {sid}  {title}\n{'=' * 66}")
        st = time.time()
        try:
            ret = fn(cfg)
        except KeyboardInterrupt:
            p(f"\n^C — {sid} durduruldu. Checkpoint'ler korundu; AYNI komut "
              "kaldigi yerden devam eder.")
            return
        except SystemExit:
            raise
        except Exception:
            tb = traceback.format_exc()
            p(tb)
            f = write_hata(sid, title, tb, cfg)
            p(f"\n!! {sid} BASARISIZ. Rapor + hazir talimat: {f}")
            p("   Icerigini Opus/Sonnet'e yapistir; duzeltme sonrasi verilen komutla devam et.")
            sys.exit(1)
        dur = time.time() - st
        if ret == "nomark":
            p(f"<<< {sid} tamam ({dur:.0f} sn) — eksik kaldi, isaretlenmedi "
              "(sonraki kosu tamamlar)")
        else:
            done[sid] = datetime.now().isoformat(timespec="seconds")
            save_state(state)
            p(f"<<< {sid} tamam ({dur:.0f} sn)")
    p(f"\n=== BITTI ({(time.time() - t0) / 60:.1f} dk) ===")
    p("Ciktilar: analytics/output/ + scouting/output/ + oturum_ciktilari/")
    p("Sirada: kapi_karari.md + raporlarin Fable ile incelenmesi (BLUEPRINT §H isaretleme).")


if __name__ == "__main__":
    main()
