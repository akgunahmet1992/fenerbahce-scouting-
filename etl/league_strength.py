"""Lig gücü katsayıları — ClubElo tabanlı (Blueprint Gün 5, sorun S2).

Composite skorları mevki İÇİNDE yüzdelik olarak hesaplanır — ama "Süper Lig'de
%90" ile "Premier League'de %90" AYNI ŞEY DEĞİL. Bu script her ligin
takımlarının ClubElo puanlarının ortalamasını alıp bir güç katsayısı üretir.
`composite.py` (Gün 6) bunu okuyup skorları düzeltecek.

Yöntem: `soccerdata.ClubElo().read_by_date()` TÜM dünya takımlarının güncel
Elo'sunu döner (lig filtresi YOK, index=takım adı; doğrulandı: soccerdata docs).
DB'deki her ligin (EN YENİ sezon) takım isimleri, ClubElo isimleriyle fuzzy
eşleştirilir (name_similarity reuse), eşleşen takımların Elo ortalaması alınır.
Bir ligde eşleşme oranı düşükse (< --min-coverage) o lig için MANUEL yedek
katsayı (config/league_strength_manual.yaml) kullanılır ve uyarı basılır.

Çıktı: config/league_strength.yaml — {tournament_id: {name, elo_avg,
coefficient, match_coverage, source}}.

Kullanım:
    python etl/league_strength.py
    python etl/league_strength.py --min-coverage 0.5 --min-similarity 82
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_engine  # noqa: E402
from etl.match_players import name_similarity, normalize_name  # noqa: E402

CONFIG_DIR = Path(__file__).resolve().parent.parent / "config"
MANUAL_FILE = CONFIG_DIR / "league_strength_manual.yaml"
OUT_FILE = CONFIG_DIR / "league_strength.yaml"
NEUTRAL_FALLBACK = 0.65  # ne ClubElo ne manuel değer varsa (yeni/tanınmayan lig)


def safe_print(t) -> None:
    print(str(t).encode("ascii", "replace").decode())


def db_leagues(engine) -> pd.DataFrame:
    """DB'deki ligler + EN YENİ sezondaki takım listesi (güncel kadro/transfer)."""
    return pd.read_sql("""
        SELECT p.tournament_id, p.tournament_name, p.team_name
        FROM players p
        INNER JOIN (
            SELECT tournament_id, MAX(season_id) AS max_sid
            FROM players GROUP BY tournament_id
        ) latest ON p.tournament_id = latest.tournament_id AND p.season_id = latest.max_sid
        WHERE p.team_name IS NOT NULL
    """, engine).drop_duplicates()


def match_team_elo(team_name: str, elo_df: pd.DataFrame, min_sim: float):
    """elo_df: index=takım adı, kolon 'elo'. En iyi fuzzy eşleşmenin Elo'sunu döner."""
    norm_target = normalize_name(team_name)
    best_elo, best_sim = None, 0.0
    for club in elo_df.index:
        sim = name_similarity(norm_target, normalize_name(club))
        if sim > best_sim:
            best_sim, best_elo = sim, elo_df.loc[club, "elo"]
    return best_elo if best_sim >= min_sim else None


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-coverage", type=float, default=0.4,
                    help="Bu oranın altında eşleşme olan ligler manuel yedeğe düşer")
    ap.add_argument("--min-similarity", type=float, default=80.0)
    args = ap.parse_args()

    try:
        import soccerdata as sd
    except ImportError:
        safe_print("HATA: soccerdata kurulu degil. `pip install soccerdata`")
        sys.exit(1)

    manual = {}
    if MANUAL_FILE.exists():
        manual = (yaml.safe_load(MANUAL_FILE.read_text(encoding="utf-8")) or {}).get("leagues", {})

    engine = get_engine()
    teams_df = db_leagues(engine)
    if teams_df.empty:
        safe_print("DB'de oyuncu/takim yok - once scraper calistirilmali."); return

    safe_print("ClubElo cekiliyor (tum dunya takimlari, guncel tarih)...")
    elo = sd.ClubElo()
    elo_df = elo.read_by_date()  # index=takım adı, kolonlar: rank, country, level, elo, from, to, league
    safe_print(f"  {len(elo_df)} takim Elo'su alindi.\n")

    results: dict[int, dict] = {}
    for tid, grp in teams_df.groupby("tournament_id"):
        tname = grp["tournament_name"].iloc[0]
        teams = grp["team_name"].dropna().unique().tolist()
        matched = [e for e in (match_team_elo(t, elo_df, args.min_similarity) for t in teams)
                  if e is not None]
        coverage = len(matched) / len(teams) if teams else 0.0

        if coverage >= args.min_coverage and matched:
            results[int(tid)] = {
                "name": tname, "elo_avg": round(sum(matched) / len(matched), 1),
                "coefficient": None, "match_coverage": round(coverage, 2),
                "source": "clubelo",
            }
            continue

        manual_entry = manual.get(int(tid)) or manual.get(str(tid))
        manual_coef = manual_entry.get("coefficient") if manual_entry else None
        source = "manuel" if manual_coef is not None else "notr-varsayilan"
        if manual_coef is None:
            safe_print(f"  UYARI: {tname} (id={tid}) kapsam %{coverage*100:.0f} "
                      f"ve manuel yedek yok -> notr katsayi {NEUTRAL_FALLBACK} atandi")
        results[int(tid)] = {
            "name": tname, "elo_avg": None,
            "coefficient": manual_coef if manual_coef is not None else NEUTRAL_FALLBACK,
            "match_coverage": round(coverage, 2), "source": source,
        }

    # ClubElo'dan gelenler için katsayı: bizim lig setimizdeki EN GÜÇLÜ ligin
    # Elo'suna oranla (0-1 bandı, kendi setimize göre RELATİF — global değil).
    elo_values = [r["elo_avg"] for r in results.values() if r.get("elo_avg")]
    max_elo = max(elo_values) if elo_values else None
    for r in results.values():
        if r["coefficient"] is None:
            r["coefficient"] = round(r["elo_avg"] / max_elo, 3) if max_elo else NEUTRAL_FALLBACK

    safe_print("=== LIG GUCU KATSAYILARI (Premier League referansi = 1.00) ===")
    for tid, r in sorted(results.items(), key=lambda kv: -kv[1]["coefficient"]):
        elo_s = f"elo={r['elo_avg']}" if r["elo_avg"] else "elo=-"
        safe_print(f"  {r['coefficient']:.3f} | {r['name']:28} | kaynak={r['source']:15} "
                  f"| kapsam=%{r['match_coverage']*100:3.0f} | {elo_s}")

    def _native(o):
        """numpy skalerlerini (float64/int64) python tipine çevir — yaml.safe_dump
        aksi halde RepresenterError verir."""
        if isinstance(o, dict):
            return {k: _native(v) for k, v in o.items()}
        if hasattr(o, "item"):  # numpy skaler
            return o.item()
        return o

    OUT_FILE.write_text(
        yaml.safe_dump({"leagues": _native(results)}, allow_unicode=True, sort_keys=False),
        encoding="utf-8")
    safe_print(f"\nYazildi: {OUT_FILE}")
    safe_print("composite.py bu dosyayi okuyup skorlari lig gucune gore duzeltecek (Gun 6).")


if __name__ == "__main__":
    main()
