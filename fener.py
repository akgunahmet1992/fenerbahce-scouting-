"""Fenerbahçe Scouting — KOMUTA MERKEZİ (menü tabanlı tek giriş).

Komut ezberlemeden tüm işleri buradan yaparsın:
    python fener.py

Numara seçersin, gerisini hallederiz. Ctrl-C bir işi keser ve menüye döner
(pipeline zaten resume'lu — kaldığı yerden devam eder).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PY = sys.executable

C = {  # basit renkler (Windows Terminal/PowerShell destekler)
    "b": "\033[1m", "d": "\033[2m", "g": "\033[32m", "y": "\033[33m",
    "c": "\033[36m", "r": "\033[31m", "0": "\033[0m",
}


def run(script: str, *args: str) -> None:
    """Bir scripti alt-süreç olarak çalıştırır (aynı venv, proje kökünde)."""
    cmd = [PY, str(ROOT / script), *args]
    print(f"{C['d']}$ {' '.join([Path(PY).name, script, *args])}{C['0']}\n")
    try:
        subprocess.run(cmd, cwd=str(ROOT))
    except KeyboardInterrupt:
        print(f"\n{C['y']}^C — iş durduruldu, menüye dönülüyor.{C['0']}")


def ask(prompt: str, default: str = "") -> str:
    d = f" [{default}]" if default else ""
    try:
        v = input(f"{C['c']}{prompt}{d}: {C['0']}").strip()
    except (EOFError, KeyboardInterrupt):
        return default
    return v or default


# ---- interaktif eylemler ----
def act_similar():
    name = ask("Hedef oyuncu adı (kısmi olur)")
    if not name:
        return
    cheaper = ask("Sadece daha ucuz benzerler? (e/h)", "h").lower().startswith("e")
    args = ["--like", name] + (["--cheaper"] if cheaper else [])
    run("scouting/similarity.py", *args)


def act_role():
    run("scouting/roles.py", "--list")
    role = ask("\nRol anahtarı (yukarıdan)")
    if not role:
        return
    age = ask("Maks yaş", "23")
    run("scouting/roles.py", "--role", role, "--max-age", age)


def act_radar():
    p1 = ask("Oyuncu adı")
    if not p1:
        return
    p2 = ask("Karşılaştırılacak 2. oyuncu (boş = tek)")
    args = ["--player", p1] + (["--compare", p2] if p2 else [])
    run("scouting/radar.py", *args)


def act_report():
    age = ask("Maks yaş", "23")
    val = ask("Maks piyasa değeri (EUR)", "25000000")
    run("scouting/scout_report.py", "--max-age", age, "--max-value", val, "--radar", "5")


def act_trend():
    age = ask("Maks yaş (boş = tüm yaşlar)")
    seasons = ask("Min sezon sayısı (2 veya 3)", "2")
    args = ["--min-seasons", seasons] + (["--max-age", age] if age else [])
    run("scouting/trend.py", *args)


# ---- menü tanımı: (etiket, eylem) ----
REPORTS_ONLY = "composite,value-model,potential,yerli-report,transfer-list,report"
MENU = [
    ("baslik", "PIPELINE (veri + zenginleştirme + raporlar)"),
    ("Tüm pipeline'ı çalıştır (resume'lu)", lambda: run("run_pipeline.py")),
    ("Sadece raporları üret (veri hazırsa)", lambda: run("run_pipeline.py", "--only", REPORTS_ONLY)),
    ("Pipeline durumu (ne bitti?)", lambda: run("run_pipeline.py", "--status")),
    ("Tam yeniden — TARAMA dahil (uzun)", lambda: run("run_pipeline.py", "--full")),
    ("Checkpoint'i sıfırla (baştan başla)", lambda: run("run_pipeline.py", "--reset")),
    ("baslik", "RAPORLAR / LİSTELER  (çıktı: scouting/output/)"),
    ("Birleşik scout raporu (Excel + radar)", act_report),
    ("Yerli U23 listesi", lambda: run("scouting/yerli_u23.py")),
    ("Mevki-bazlı transfer listesi", lambda: run("scouting/build_transfer_list.py")),
    ("Değer / Moneyball listesi", lambda: run("scouting/value_model.py", "--max-age", "23", "--max-value", "25000000")),
    ("Potansiyel / genç yetenek", lambda: run("scouting/potential.py", "--max-age", "21")),
    ("Gelişim trendi (3 sezon: yükselen/düşen)", act_trend),
    ("baslik", "ARAMA / TARAMA"),
    ("Benzer oyuncu / ucuz alternatif ara", act_similar),
    ("Rol bazlı tarama (poacher, DLP...)", act_role),
    ("Oyuncu radarı (PNG, 1-2 oyuncu)", act_radar),
    ("Santrafor tarama", lambda: run("scouting/find_striker.py")),
    ("Wonderkid tarama", lambda: run("scouting/wonderkids.py")),
    ("baslik", "DİĞER"),
    ("Veri kalitesi raporu", lambda: run("etl/data_quality.py")),
]


def build_numbered():
    """(numara -> eylem) sözlüğü + ekran satırları."""
    actions, lines, n = {}, [], 0
    for label, act in MENU:
        if label == "baslik":  # act = bölüm başlığı metni
            lines.append(f"\n {C['y']}{C['b']}{act}{C['0']}")
            continue
        n += 1
        actions[str(n)] = act
        lines.append(f"   {C['g']}{n:>2}{C['0']}) {label}")
    return actions, lines


def main():
    actions, lines = build_numbered()
    header = (f"{C['b']}{C['c']}"
              "\n╔══════════════════════════════════════════════════╗"
              "\n║      FENERBAHÇE SCOUTING — KOMUTA MERKEZİ        ║"
              "\n╚══════════════════════════════════════════════════╝"
              f"{C['0']}")
    while True:
        print(header)
        for ln in lines:
            print(ln)
        print(f"\n    {C['r']} 0{C['0']}) Çıkış")
        choice = ask("\nSeçim")
        if choice in ("0", "q", "Q", "cikis", "çıkış"):
            print("Görüşürüz! 🔵🟡"); break
        act = actions.get(choice)
        if act is None:
            print(f"{C['r']}Geçersiz seçim.{C['0']}"); continue
        print()
        act()
        try:
            input(f"\n{C['d']}— Devam için Enter —{C['0']}")
        except (EOFError, KeyboardInterrupt):
            print()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nÇıkıldı.")
