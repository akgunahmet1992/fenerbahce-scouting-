"""git_yukle.py — degisiklikleri GUVENLI sekilde GitHub'a yukler.

Neden ayri script: `git add -A` dikkatsiz kullanildiginda .env gibi gizli
dosyalari repoya sokabilir. Bu script once GUVENLIK TARAMASI yapar, sifre
sizintisi riski gorurse YUKLEMEYI IPTAL EDER.

Kullanim:
    python git_yukle.py                      # ne yuklenecek GOSTERIR (dry-run)
    python git_yukle.py --uygula             # gercekten commit + push
    python git_yukle.py --uygula -m "mesaj"  # kendi commit mesajinla

=== NOT ===
- Varsayilan DRY-RUN'dir; hicbir sey gondermez. Yuklemek icin --uygula sart.
- Guvenlik taramasi: .env, *.key, *.pem, id_rsa, credentials* dosyalari
  staged listede gorunurse islem DURUR.
- Konsol ciktisi ASCII-guvenli (Windows PowerShell uyumu).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Bu desenlerden biri staged listeye girerse YUKLEME IPTAL edilir.
YASAKLI = (".env", ".key", ".pem", "id_rsa", "credentials", "secret", ".pfx")


def s(t="") -> None:
    print(str(t).encode("ascii", "replace").decode())


def git(*args: str, kontrol: bool = True) -> str:
    """git komutunu proje kokunde calistir, stdout dondur."""
    r = subprocess.run(["git", *args], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if kontrol and r.returncode != 0:
        s(f"!! git {' '.join(args)} basarisiz (rc={r.returncode})")
        if r.stderr.strip():
            s(r.stderr.strip()[:600])
        sys.exit(1)
    return (r.stdout or "").strip()


def guvenlik_taramasi(dosyalar: list[str]) -> list[str]:
    """Gizli dosya sizintisi riski tasiyanlari dondurur (bos = temiz)."""
    riskli = []
    for d in dosyalar:
        ad = d.lower()
        # .env.example guvenlidir (sifresiz sablon) - onu haric tut
        if ad.endswith(".env.example") or ad.endswith("env.example"):
            continue
        if any(y in ad for y in YASAKLI):
            riskli.append(d)
    return riskli


def main() -> None:
    ap = argparse.ArgumentParser(description="Guvenli git yukleyici")
    ap.add_argument("--uygula", action="store_true",
                    help="gercekten commit + push yap (varsayilan: sadece goster)")
    ap.add_argument("-m", "--mesaj", help="commit mesaji")
    args = ap.parse_args()

    if not (ROOT / ".git").exists():
        s("!! Burasi bir git deposu degil: " + str(ROOT))
        sys.exit(1)

    s("=" * 60)
    s("  GIT YUKLEYICI" + ("  [UYGULA]" if args.uygula else "  [DRY-RUN]"))
    s("=" * 60)

    dal = git("rev-parse", "--abbrev-ref", "HEAD")
    uzak = git("remote", "get-url", "origin", kontrol=False) or "(uzak repo yok)"
    s(f"  dal   : {dal}")
    s(f"  uzak  : {uzak}")

    # --- degisiklikleri hazirla ---
    git("add", "-A")
    staged = [ln for ln in git("diff", "--cached", "--name-only").splitlines() if ln]

    if not staged:
        s("\n  Degisiklik yok - yuklenecek bir sey bulunamadi.")
        return

    # --- GUVENLIK TARAMASI (en kritik adim) ---
    riskli = guvenlik_taramasi(staged)
    if riskli:
        s("\n!! GUVENLIK UYARISI - YUKLEME IPTAL EDILDI !!")
        s("   Su dosyalar gizli bilgi tasiyor olabilir:")
        for d in riskli:
            s(f"     - {d}")
        s("\n   Cozum: bu dosyalari .gitignore'a ekle, sonra:")
        s("     git reset")
        s("   Ardindan bu scripti tekrar calistir.")
        git("reset", kontrol=False)  # staged alani temizle, guvende kal
        sys.exit(2)

    s(f"\n  GUVENLIK TARAMASI: TEMIZ (.env ve benzeri dosya yok)")
    s(f"\n  Yuklenecek {len(staged)} dosya:")
    for d in staged[:25]:
        s(f"    + {d}")
    if len(staged) > 25:
        s(f"    ... ve {len(staged) - 25} dosya daha")

    mesaj = args.mesaj or f"Guncelleme {date.today():%Y-%m-%d}"

    if not args.uygula:
        s("\n" + "-" * 60)
        s("  DRY-RUN - hicbir sey gonderilmedi.")
        s(f'  Yuklemek icin:  python git_yukle.py --uygula -m "{mesaj}"')
        git("reset", kontrol=False)  # dry-run'da staged birakma
        return

    # --- commit + push ---
    s(f"\n  commit mesaji: {mesaj}")
    tam_mesaj = mesaj + "\n\nCo-Authored-By: Claude <noreply@anthropic.com>"
    r = subprocess.run(["git", "commit", "-m", tam_mesaj], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        s("!! commit basarisiz:")
        s(((r.stdout or "") + (r.stderr or "")).strip()[:600])
        sys.exit(1)
    s("  commit tamam.")

    s("  push ediliyor... (GitHub girisi istenebilir)")
    r = subprocess.run(["git", "push"], cwd=str(ROOT),
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    cikti = ((r.stdout or "") + (r.stderr or "")).strip()
    if r.returncode != 0:
        s("!! push basarisiz:")
        s(cikti[:600])
        s("\n  Commit YAPILDI ama gonderilemedi. Baglanti duzelince:  git push")
        sys.exit(1)

    s("  push tamam.")
    if cikti:
        s("  " + cikti.splitlines()[-1][:120])
    s("\n" + "=" * 60)
    s("  YUKLEME BASARILI")
    s("=" * 60)


if __name__ == "__main__":
    main()
