"""Fenerbahçe scouting — TEK GİRİŞ pipeline (Ctrl-C ile durdurulup devam edebilir).

Tüm ETL + zenginleştirme + rapor adımlarını sırayla çalıştırır. Her adım ayrı bir
alt-süreç (aynı venv). **Checkpoint'li resume:** tamamlanan adımlar
`.pipeline_state.json`'a yazılır; Ctrl-C ile durdurup TEKRAR çalıştırınca biten
adımlar atlanır, yarım kalan adımdan devam edilir. Uzun adımlar (attributes,
transfermarkt) zaten DB bayrağıyla satır-satır kaldığı yerden sürer → "aynı yerden
devam" gerçek anlamda çalışır.

Örnekler:
    python run_pipeline.py                 # varsayılan: enrich + kalibrasyon + raporlar
    python run_pipeline.py --full          # tarama (3 sezon) dahil her şey
    python run_pipeline.py --status        # checkpoint durumunu göster
    python run_pipeline.py --reset         # checkpoint'i sıfırla (baştan)
    python run_pipeline.py --redo report   # biten adımı yeniden çalıştır
    python run_pipeline.py --only understat,report
    python run_pipeline.py --list          # adımları listele
    python run_pipeline.py --dry-run       # çalışacak komutları bas
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable
STATE_FILE = ROOT / ".pipeline_state.json"

# Her stage: key, başlık, cmd (script argümanları; None => in-process schema),
# needs (import edilebilir bağımlılıklar), long (uzun sürer), full_only (yalnız --full),
# optional (hata/eksik bağımlılık pipeline'ı DURDURMAZ — uyarı verip geçer).
STAGES = [
    {"key": "schema", "title": "Şema uygula (sql/001+002+003, idempotent)",
     "cmd": None, "needs": [], "long": False, "full_only": False, "optional": False},
    # --- Veri toplama (yalnız --full; checkpoint sayesinde tekrar güvenli) ---
    {"key": "scrape-cur", "title": "Sofascore tarama — güncel sezon (25/26)",
     "cmd": ["etl/sofascore_scraper.py"], "needs": ["playwright"],
     "long": True, "full_only": True, "optional": False},
    {"key": "scrape-h1", "title": "Sofascore tarama — 24/25 (tarihsel)",
     "cmd": ["etl/sofascore_scraper.py", "--season-back", "1", "--skip-squads"],
     "needs": ["playwright"], "long": True, "full_only": True, "optional": False},
    {"key": "scrape-h2", "title": "Sofascore tarama — 23/24 (tarihsel)",
     "cmd": ["etl/sofascore_scraper.py", "--season-back", "2", "--skip-squads"],
     "needs": ["playwright"], "long": True, "full_only": True, "optional": False},
    # --- Zenginleştirme ---
    {"key": "attributes", "title": "Attribute overview zenginleştirme (satır-resumable)",
     "cmd": ["etl/enrich_attributes.py", "--min-minutes", "450"],
     "needs": ["playwright"], "long": True, "full_only": False, "optional": False},
    {"key": "understat", "title": "Understat xG/xA (top-5; ağ-bloklu olabilir → optional)",
     "cmd": ["etl/enrich_understat.py"], "needs": ["soccerdata"],
     "long": False, "full_only": False, "optional": True},
    {"key": "transfermarkt", "title": "Transfermarkt sözleşme/değer trendi (satır-resumable)",
     "cmd": ["etl/enrich_transfermarkt.py"], "needs": [],
     "long": True, "full_only": False, "optional": False},
    # --- Kalite + kalibrasyon ---
    {"key": "quality", "title": "Veri kalitesi raporu",
     "cmd": ["etl/data_quality.py"], "needs": [], "long": False,
     "full_only": False, "optional": True},
    {"key": "league-strength", "title": "Lig gücü katsayıları (ClubElo)",
     "cmd": ["etl/league_strength.py"], "needs": ["soccerdata"],
     "long": False, "full_only": False, "optional": False},
    # --- Raporlar / çıktılar ---
    {"key": "composite", "title": "Kompozit tema skorları (composites.csv)",
     "cmd": ["scouting/composite.py"], "needs": [], "long": False,
     "full_only": False, "optional": False},
    {"key": "value-model", "title": "Değer/Moneyball listesi (value_model.csv)",
     "cmd": ["scouting/value_model.py", "--max-age", "23", "--max-value", "25000000"],
     "needs": [], "long": False, "full_only": False, "optional": False},
    {"key": "trend", "title": "Gelişim trendi — 3 sezon eğimi (trend.csv)",
     "cmd": ["scouting/trend.py"], "needs": [], "long": False,
     "full_only": False, "optional": False},
    {"key": "potential", "title": "Potansiyel/yaş-projeksiyon (trend'li, potential.csv)",
     "cmd": ["scouting/potential.py", "--max-age", "21"],
     "needs": [], "long": False, "full_only": False, "optional": False},
    {"key": "yerli-report", "title": "Yerli U23 çoklu-model (yerli_u23.xlsx)",
     "cmd": ["scouting/yerli_u23.py"], "needs": [], "long": False,
     "full_only": False, "optional": False},
    {"key": "transfer-list", "title": "Mevki-bazlı transfer listesi (Fener_transfer_list.xlsx)",
     "cmd": ["scouting/build_transfer_list.py"], "needs": [], "long": False,
     "full_only": False, "optional": False},
    {"key": "report", "title": "Birleşik scout raporu (scout_report.xlsx + radar)",
     "cmd": ["scouting/scout_report.py", "--max-age", "23",
             "--max-value", "25000000", "--radar", "5"],
     "needs": ["matplotlib"], "long": False, "full_only": False, "optional": False},
]
STAGE_BY_KEY = {s["key"]: s for s in STAGES}


# ---------------------------------------------------------------- checkpoint
def load_state() -> dict:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return {"completed": {}, "last_run": None}


def save_state(state: dict) -> None:
    state["last_run"] = datetime.now().isoformat(timespec="seconds")
    STATE_FILE.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")


def has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ImportError, ValueError):
        return False


# ---------------------------------------------------------------- stage seçimi
def resolve_stages(args) -> list[dict]:
    if args.only:
        keys = [k.strip() for k in args.only.split(",") if k.strip()]
    elif args.stages:
        keys = [k.strip() for k in args.stages.split(",") if k.strip()]
    else:
        keys = [s["key"] for s in STAGES if args.full or not s["full_only"]]

    unknown = [k for k in keys if k not in STAGE_BY_KEY]
    if unknown:
        sys.exit(f"Bilinmeyen stage: {', '.join(unknown)}. --list ile bak.")
    chosen = [STAGE_BY_KEY[k] for k in keys]

    if args.from_stage:
        idx = next((i for i, s in enumerate(chosen) if s["key"] == args.from_stage), None)
        if idx is None:
            sys.exit(f"--from {args.from_stage} seçili listede yok.")
        chosen = chosen[idx:]
    if args.to_stage:
        idx = next((i for i, s in enumerate(chosen) if s["key"] == args.to_stage), None)
        if idx is None:
            sys.exit(f"--to {args.to_stage} seçili listede yok.")
        chosen = chosen[:idx + 1]
    if args.skip:
        skip = {k.strip() for k in args.skip.split(",")}
        chosen = [s for s in chosen if s["key"] not in skip]
    return chosen


def preflight(stages: list[dict]) -> set[str]:
    """Bağımlılık kontrolü. Zorunlu stage'in eksik bağımlılığı → çık.
    Optional stage'in eksik bağımlılığı → o stage atlanır (set olarak döner)."""
    hard: dict[str, list[str]] = {}
    skip_optional: set[str] = set()
    for s in stages:
        missing = [d for d in s["needs"] if not has_module(d)]
        if not missing:
            continue
        if s["optional"]:
            skip_optional.add(s["key"])
            print(f"  ~ [{s['key']}] atlanıyor — eksik: {', '.join(missing)} (optional)")
        else:
            for d in missing:
                hard.setdefault(d, []).append(s["key"])
    if hard:
        print("!! Eksik ZORUNLU bağımlılık(lar) — pipeline başlatılmadı:")
        for dep, keys in hard.items():
            print(f"   `{dep}` gerekli ({', '.join(keys)}) → pip install {dep}")
        print(f"\n   Kur:  {PY} -m pip install {' '.join(hard)}")
        sys.exit(1)
    return skip_optional


# ---------------------------------------------------------------- çalıştırma
def run_schema() -> int:
    sys.path.insert(0, str(ROOT))
    from db import apply_schema  # noqa: PLC0415
    apply_schema()
    print("Şema uygulandı (sql/*.sql).")
    return 0


def run_stage(stage: dict) -> int:
    if stage["cmd"] is None:
        return run_schema()
    cmd = [PY, str(ROOT / stage["cmd"][0]), *stage["cmd"][1:]]
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(cmd, cwd=str(ROOT)).returncode


def cmd_str(stage: dict) -> str:
    if stage["cmd"] is None:
        return "apply_schema() [in-process]"
    return " ".join([Path(PY).name, stage["cmd"][0], *stage["cmd"][1:]])


# ---------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--full", action="store_true", help="Yeniden tarama adımlarını da dahil et")
    ap.add_argument("--stages", help="Sadece bu stage'ler (virgüllü)")
    ap.add_argument("--only", help="--stages ile aynı (kısa ad)")
    ap.add_argument("--from", dest="from_stage", help="Bu stage'den itibaren")
    ap.add_argument("--to", dest="to_stage", help="Bu stage'e kadar")
    ap.add_argument("--skip", help="Bu stage'leri atla (virgüllü)")
    ap.add_argument("--redo", help="Checkpoint'te tamamlanmış olsa da yeniden çalıştır (virgüllü)")
    ap.add_argument("--reset", action="store_true",
                    help="Checkpoint'i sıfırla ve çık (sonraki koşu baştan başlar)")
    ap.add_argument("--status", action="store_true", help="Checkpoint durumunu göster ve çık")
    ap.add_argument("--keep-going", action="store_true", help="Zorunlu hata olsa da devam et")
    ap.add_argument("--dry-run", action="store_true", help="Çalıştırma, komutları bas")
    ap.add_argument("--list", action="store_true", help="Stage'leri listele ve çık")
    args = ap.parse_args()

    if args.list:
        print("=== STAGE'LER (sıra) ===")
        for s in STAGES:
            tags = [t for t, on in (("full-only", s["full_only"]), ("uzun", s["long"]),
                    ("optional", s["optional"])) if on]
            if s["needs"]:
                tags.append("needs: " + "+".join(s["needs"]))
            print(f"  {s['key']:16} {s['title']}" + (f"  [{', '.join(tags)}]" if tags else ""))
        return

    if args.reset:
        # Sadece sıfırla ve ÇIK — yanlışlıkla tüm pipeline'ı başlatmamak için.
        STATE_FILE.unlink(missing_ok=True)
        print("Checkpoint sıfırlandı. Sonraki koşu baştan başlar.")
        return

    state = load_state()

    if args.status:
        done = state.get("completed", {})
        print(f"=== CHECKPOINT ({STATE_FILE.name}) — son koşu: {state.get('last_run')} ===")
        for s in STAGES:
            mark = "✓" if s["key"] in done else "·"
            extra = f"  ({done[s['key']].get('at','')})" if s["key"] in done else ""
            print(f"  {mark} {s['key']}{extra}")
        return

    stages = resolve_stages(args)
    if not stages:
        print("Çalıştırılacak stage yok."); return

    redo = {k.strip() for k in args.redo.split(",")} if args.redo else set()
    print("Seçilen sıra: " + " -> ".join(s["key"] for s in stages))

    if args.dry_run:
        for s in stages:
            done = s["key"] in state["completed"] and s["key"] not in redo
            flag = " [checkpoint: atlanacak]" if done else ""
            print(f"  [{s['key']}] {cmd_str(s)}{flag}")
        return

    skip_optional = preflight(stages)

    results: list[tuple[str, str, float]] = []
    t0 = time.time()
    interrupted = False
    for s in stages:
        key = s["key"]
        if key in state["completed"] and key not in redo:
            print(f"\n>>> [{key}] ✓ atlandı (checkpoint — tamamlandı)")
            results.append((key, "✓ atlandı", 0.0))
            continue
        if key in skip_optional:
            results.append((key, "~ atlandı (dep yok)", 0.0))
            continue

        print(f"\n{'='*70}\n>>> [{key}] {s['title']}\n{'='*70}", flush=True)
        st = time.time()
        try:
            rc = run_stage(s)
        except KeyboardInterrupt:
            print(f"\n^C — [{key}] kullanıcı tarafından durduruldu. Checkpoint korundu; "
                  f"tekrar çalıştırınca bu adımdan (satır-resumable ise kaldığı yerden) devam eder.")
            interrupted = True
            break
        except Exception as exc:  # noqa: BLE001
            rc = 1
            print(f"!! [{key}] istisna: {exc}")
        dur = time.time() - st

        if rc == 0:
            state["completed"][key] = {"at": datetime.now().isoformat(timespec="seconds"),
                                       "dur": round(dur, 1)}
            save_state(state)
            results.append((key, "✓", dur))
        else:
            results.append((key, f"✗ (rc={rc})", dur))
            if s["optional"]:
                print(f"  ~ [{key}] optional — hata yok sayıldı, devam ediliyor "
                      f"(complete işaretlenmedi, sonra tekrar denenir).")
                continue
            if not args.keep_going:
                print(f"\n!! [{key}] başarısız (rc={rc}) — pipeline durdu "
                      f"(--keep-going ile devam edebilirsin). Checkpoint korundu.")
                break

    print(f"\n{'='*70}\n=== ÖZET (toplam {time.time()-t0:.0f} sn) ===")
    for key, status, dur in results:
        print(f"  {status:20} {key:16} {dur:6.0f} sn")
    if interrupted:
        print("\nDurduruldu. Aynı komutu tekrar çalıştır → kaldığın yerden devam eder.")
    elif any(r[1].startswith("✗") for r in results):
        sys.exit(1)
    else:
        print("\nTüm seçili adımlar tamam. Çıktılar: scouting/output/")


if __name__ == "__main__":
    main()
