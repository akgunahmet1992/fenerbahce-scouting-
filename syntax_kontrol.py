"""Buyuk kosu dosyalarinin toplu syntax kontrolu (ast.parse — calistirmaz).
Kullanim: .\\.venv\\Scripts\\python.exe syntax_kontrol.py
Hepsi OK ise "18/18 OK" basar; FAIL varsa satirini Opus/Sonnet'e yapistir.
"""
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    "tek_komut.py", "temizlik.py", "etl/match_scraper.py", "etl/data_quality.py",
    "analytics/panel.py", "analytics/shrunk_metrics.py", "analytics/league_bridge.py",
    "analytics/opponent_adjust.py", "analytics/aging.py", "analytics/rapm.py",
    "analytics/validate_v2.py", "analytics/team_model.py", "analytics/team_style.py",
    "analytics/player_fit.py", "analytics/win_contribution.py", "analytics/week_form.py",
    "analytics/export_dashboard_json.py", "scouting/scout_report_v2.py",
]

bad = 0
for f in FILES:
    try:
        ast.parse((ROOT / f).read_text(encoding="utf-8"), filename=f)
        print("OK   " + f)
    except SyntaxError as e:
        bad += 1
        print("FAIL " + f + " -> " + str(e))
print(f"\n{len(FILES) - bad}/{len(FILES)} OK")
sys.exit(1 if bad else 0)
