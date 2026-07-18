"""temizlik.py — ölü / FM26-bakiyesi dosyaları ARŞİVLER (ASLA SİLMEZ).

BLUEPRINT ilkesi korunur: hiçbir dosya silinmez. Bu araç kürasyonlu aday
listesini önce REFERANS TARAMASINDAN geçirir (aktif bir .py ya da KOMUTLAR.txt
adayı kullanıyorsa aday ATLANIR), sonra _arsiv/<tarih>/ altına TAŞIR.
Gerçek silme kararını sen verirsin: arşivi gözden geçirip klasörü kendin
boşaltırsın (ya da --geri-al ile geri getirirsin).

Kullanım:
    python temizlik.py                    # DRY-RUN: ne olacagini listeler
    python temizlik.py --uygula           # arsive TASIR
    python temizlik.py --geri-al 20260716 # o tarihli arsivi geri getirir

=== OPUS/SONNET NOTU ===
- Yeni aday eklemek: ADAYLAR listesine (yol, kategori, gerekce) satiri.
- Referans taramasi bilerek MUHAFAZAKARDIR (yanlis pozitif = dosya kalir,
  zarar yok). Taramayi gevsetme.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ARSIV = ROOT / "_arsiv"
EXCLUDE_DIRS = {".venv", "_arsiv", ".git", "__pycache__", "oturum_ciktilari",
                "node_modules"}

# (goreli yol, kategori, gerekce) — kurasyon: proje hafizasi + BLUEPRINT §A.
# v1 scouting/*.py ve etl/sofascore_scraper.py AKTIF — listeye ASLA girmez.
ADAYLAR = [
    ("models", "FM26 bakiyesi",
     "drop edilen fm_players/real_world_stats tablolarina bagli eski modeller"),
    ("reports", "FM26 bakiyesi",
     "eski FM26 rapor katmani (aktif raporlar scouting/output altinda)"),
    ("etl/match_players.py", "FM26 bakiyesi", "FM26 mac yukleyici (kaynak yok)"),
    ("etl/fetch_real_world.py", "FM26 bakiyesi", "drop edilen tablolara yazar"),
    ("etl/load_fm_export.py", "FM26 bakiyesi", "FM26 export yukleyici (editor yok)"),
    ("etl/scraper.py", "FM26 bakiyesi", "eski Transfermarkt requests scraper (403'lu)"),
    ("fm_attributes.py", "FM26 bakiyesi", "FM26 attribute sozlugu"),
    ("config/weights_attribute.yaml", "FM26 bakiyesi", "FM26 agirliklari"),
    ("config/weights_role_based.yaml", "FM26 bakiyesi", "FM26 rol agirliklari"),
    ("config/weights_value.yaml", "FM26 bakiyesi", "FM26 deger agirliklari"),
    ("etl/probe_fields.py", "isi bitti", "tek seferlik alan probe'u"),
    ("etl/probe_match_endpoints.py", "isi bitti",
     "WP1.2 probe'u — raporu etl/probe_match_output.md KALIYOR"),
]


def s(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def _patterns(rel: str) -> list[re.Pattern]:
    """Adayin AKTIF kodda gecip gecmedigini yakalayacak desenler."""
    pth = Path(rel)
    pats: list[re.Pattern] = []
    if pth.suffix == ".py":
        mod = ".".join(pth.with_suffix("").parts)        # etl.scraper
        pats.append(re.compile(rf"(?<![\w.]){re.escape(mod)}(?![\w])"))
        # dosya adi: onunde harf/altcizgi OLMAYACAK (sofascore_scraper.py
        # icindeki 'scraper.py' yanlis pozitifini engeller)
        pats.append(re.compile(rf"(?<![\w]){re.escape(pth.name)}"))
    elif pth.suffix in (".yaml", ".yml"):
        pats.append(re.compile(re.escape(pth.name)))
    else:  # klasor adayi
        pats.append(re.compile(rf"(?<![\w.]){re.escape(rel)}(?![\w])"))
        pats.append(re.compile(rf"(?<![\w]){re.escape(rel)}[/\\]"))
    return pats


def _scan_sources() -> list[tuple[Path, str]]:
    """Taranacak aktif kaynaklar: tum .py + KOMUTLAR.txt (adaylar ve bu dosya haric)."""
    cand_paths = [(ROOT / rel).resolve() for rel, _, _ in ADAYLAR]
    cand_dirs = [p for p in cand_paths if p.is_dir()]

    def is_candidate(f: Path) -> bool:
        if f in cand_paths:
            return True
        return any(f.is_relative_to(d) for d in cand_dirs)

    out = []
    for f in ROOT.rglob("*.py"):
        rf = f.resolve()
        if any(part in EXCLUDE_DIRS for part in rf.parts):
            continue
        if rf.name == "temizlik.py" or is_candidate(rf):
            continue
        try:
            out.append((rf, rf.read_text(encoding="utf-8", errors="ignore")))
        except OSError:
            continue
    komutlar = ROOT / "KOMUTLAR.txt"
    if komutlar.exists():
        out.append((komutlar, komutlar.read_text(encoding="utf-8", errors="ignore")))
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description="Olu dosya arsivleyici (SILMEZ)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--uygula", action="store_true", help="_arsiv/<tarih>/ altina tasi")
    g.add_argument("--geri-al", dest="geri_al", metavar="YYYYMMDD",
                   help="o tarihli arsivi geri getir")
    args = ap.parse_args()

    if args.geri_al:
        kaynak = ARSIV / args.geri_al
        if not kaynak.exists():
            sys.exit(f"arsiv bulunamadi: {kaynak}")
        n = 0
        for f in sorted(kaynak.rglob("*")):
            if not f.is_file():
                continue
            hedef = ROOT / f.relative_to(kaynak)
            if hedef.exists():
                s(f"  ! hedef zaten var, atlandi: {hedef.relative_to(ROOT)}")
                continue
            hedef.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(hedef))
            n += 1
        s(f"{n} dosya geri tasindi.")
        return

    srcs = _scan_sources()
    s(f"=== TEMIZLIK — referans taramasi: {len(srcs)} aktif kaynak dosya ===")
    plan = []
    for rel, kat, neden in ADAYLAR:
        p = ROOT / rel
        if not p.exists():
            s(f"  [yok       ] {rel}")
            continue
        pats = _patterns(rel)
        hits = [pth.name for pth, txt in srcs if any(pt.search(txt) for pt in pats)]
        if hits:
            s(f"  [REFERANSLI] {rel} — ATLANIR (kullanan: {', '.join(hits[:4])})")
            continue
        s(f"  [arsivlenir] {rel}  ({kat}: {neden})")
        plan.append(rel)

    if not args.uygula:
        s(f"\nDRY-RUN: {len(plan)} aday arsivlenebilir. Tasimak icin: "
          "python temizlik.py --uygula")
        return

    tarih = date.today().strftime("%Y%m%d")
    hedef_kok = ARSIV / tarih
    n = 0
    for rel in plan:
        dst = hedef_kok / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(ROOT / rel), str(dst))
        s(f"  tasindi: {rel} -> _arsiv/{tarih}/{rel}")
        n += 1
    s(f"\n{n} oge arsivlendi (SILINMEDI). Geri almak icin: "
      f"python temizlik.py --geri-al {tarih}")


if __name__ == "__main__":
    main()
