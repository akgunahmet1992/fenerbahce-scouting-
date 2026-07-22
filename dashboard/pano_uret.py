"""Pano üretici: dashboard/pano_template.html + analytics/output/dashboard_data.json
→ dashboard/pano.html (kendi kendine yeten tek dosya; veri gömülü).

Kullanım:  python dashboard/pano_uret.py
Sonrası :  dashboard/pano.html, Artifact olarak MEVCUT pano URL'sine yayınlanır
           (URL proje hafızasında ve GOREVLER.md'de).
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TPL = ROOT / "dashboard" / "pano_template.html"
VERI = ROOT / "analytics" / "output" / "dashboard_data.json"
HEDEF = ROOT / "dashboard" / "pano.html"


def main() -> None:
    veri = json.load(open(VERI, encoding="utf-8"))
    js = json.dumps(veri, ensure_ascii=False,
                    separators=(",", ":")).replace("</", "<\\/")
    tpl = TPL.read_text(encoding="utf-8")
    assert "__VERI__" in tpl, "sablonda __VERI__ yer tutucusu yok!"
    HEDEF.write_text(tpl.replace("__VERI__", js), encoding="utf-8")
    print(f"OK  {HEDEF}  ({HEDEF.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
