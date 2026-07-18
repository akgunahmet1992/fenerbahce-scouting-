"""Fenerbahçe kadro ihtiyaç analizi: mevki grubuna (G/D/M/F) göre derinlik,
yaş ortalaması ve lig-üstü kaliteye bakıp takviye gereken mevkileri çıkarır.

Kullanım: python scouting/needs.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
# --- legacy/ klasorunden calisabilmek icin path ayari (otomatik eklendi) ---
import sys as _s
from pathlib import Path as _P
_s.path.insert(0, str(_P(__file__).resolve().parent.parent))         # scouting/
_s.path.insert(0, str(_P(__file__).resolve().parent.parent.parent))  # proje koku
# --------------------------------------------------------------------------
from scouting.common import load_fenerbahce, load_players  # noqa: E402


def analyze() -> dict:
    fb = load_fenerbahce()
    league = load_players(min_minutes=450)
    league_avg = league.groupby("position")["rating"].mean()

    needs: dict[str, dict] = {}
    for pos, grp in fb[fb["position"].notna()].groupby("position"):
        played = grp[grp["minutes_played"].fillna(0) >= 450]
        starters = played.nlargest(5, "minutes_played")
        avg_age = grp["age"].mean()
        old_share = (grp["age"] >= 29).mean()
        avg_rating = starters["rating"].mean()
        vs_league = avg_rating - league_avg.get(pos, float("nan"))
        needs[pos] = {
            "kadro": len(grp), "oynayan": len(played),
            "yas_ort": round(avg_age, 1) if avg_age == avg_age else None,
            "yasli_pay_29plus": round(old_share * 100),
            "rating_ort": round(avg_rating, 2) if avg_rating == avg_rating else None,
            "lige_gore": round(vs_league, 2) if vs_league == vs_league else None,
        }
    return needs


def main() -> None:
    needs = analyze()
    print("=== Fenerbahçe mevki analizi (Süper Lig ortalamasına göre) ===")
    for pos, d in sorted(needs.items()):
        print(f"  {pos}: kadro={d['kadro']} oynayan={d['oynayan']} "
              f"yaş_ort={d['yas_ort']} 29+_payı=%{d['yasli_pay_29plus']} "
              f"rating={d['rating_ort']} lig_farkı={d['lige_gore']:+.2f}"
              if d['lige_gore'] is not None else f"  {pos}: {d}")


if __name__ == "__main__":
    main()
