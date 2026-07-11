# Fenerbahçe Scouting — Sofascore Oyuncu Veritabanı

Sofascore'un gerçek-dünya performans verisini (rating, xG, xA, gol, asist, key
pass, top kapma, dribbling, kurtarış, hava topu vb. ~37 istatistik + kimlik,
mevki, yaş, boy, ayak, piyasa değeri) yerel MySQL'de **tek bir `players`
tablosuna** çeken proje. Fenerbahçe için kadro analizi ve transfer taraması
yapmak üzere temiz, sorgulanabilir bir oyuncu veritabanı sağlar.

## Neden Sofascore (FM26 değil)?

Proje başta Football Manager 2026 verisiyle planlandı; ancak FM26 verisini
almak Sports Interactive'in "Editor" aracını gerektiriyor (oyunun ham `.dat`/
`.fmf` dosyaları proprietary/binary, doğrudan okunamaz) ve o araç elde yoktu.
Bu yüzden **gerçek maç verisi** veren Sofascore'a geçildi. FBref ve
Transfermarkt'ın düz istekleri Cloudflare ile 403'lendiğinden, veri **gerçek
bir tarayıcı (Playwright/Chromium)** ile çekiliyor.

## Kurulum

```powershell
cd fenerbahce-scouting
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium   # tek seferlik (~150 MB)
copy .env.example .env
```

`.env` dosyasını kendi MySQL bilgilerinle doldur (`DB_HOST`, `DB_PORT`,
`DB_USER`, `DB_PASSWORD`, `DB_NAME`). Veritabanı yoksa scraper otomatik
oluşturur; `players` tablosu da ilk çalıştırmada `apply_schema()` ile otomatik
kurulur.

## Kullanım

Tek komut: Sofascore'dan çekip `players` tablosuna yazar.

```powershell
# config/sofascore_leagues.yaml'daki aktif ligler (varsayılan: Süper Lig)
.\.venv\Scripts\python.exe etl\sofascore_scraper.py

# ya da doğrudan lig id'leriyle (config'i yok sayar):
.\.venv\Scripts\python.exe etl\sofascore_scraper.py --leagues 52,17,8,23,35,34

# belirli sezon:            --season 77805
# görünür tarayıcı (debug): --headful
# sadece istatistik (hızlı, kimlik/piyasa değeri gelmez): --skip-squads
```

Her lig için: lig-sezon istatistikleri (oynamış oyuncular) + takım kadroları
(oynamamış yedek/genç dahil kimlik) birleştirilip **oyuncu başına tek satır**
olarak `players`'a yazılır. Lig adı API'den alınır. Bir ligin hatası
diğerlerini durdurmaz (her lig `try/except` ile sarılı). Tekrar çalıştırmak
güvenli — `(sofascore_id, tournament_id, season_id)` üzerinden upsert eder.

### Lig id'leri nereden bulunur?

Sofascore'da ligin sayfasını aç, URL'nin sonundaki sayı `tournament_id`'dir
(ör. `.../super-lig/52` → 52). Yaygın id'ler `config/sofascore_leagues.yaml`
içinde hazır (yorumlu) duruyor.

## Veritabanı: tek tablo `players`

Bir satır = bir oyuncunun bir ligdeki bir sezonu. Şema:
`sql/001_schema_players.sql`. Öne çıkan kolonlar:

- **Kimlik**: `sofascore_id`, `name`, `position` (G/D/M/F), `detailed_positions`,
  `date_of_birth`, `age`, `height_cm`, `preferred_foot`, `country`,
  `market_value_eur`, `profile_url`
- **Bağlam**: `team_name`, `tournament_name`, `season_label`
- **Performans**: `rating`, `goals`, `assists`, `expected_goals`,
  `expected_assists`, `minutes_played`, `key_passes`, `tackles`,
  `interceptions`, `successful_dribbles`, `saves`, `goals_prevented`,
  `aerial_duels_won`, ... (~37 stat)

Örnek sorgular:

```sql
-- Lig başına oyuncu sayısı
SELECT tournament_name, COUNT(*) FROM players GROUP BY tournament_name;

-- 500+ dakika oynamışlar, rating'e göre en iyi 20
SELECT name, position, age, team_name, rating, goals, assists, market_value_eur
FROM players WHERE minutes_played >= 500 ORDER BY rating DESC LIMIT 20;

-- Genç + verimli orta saha adayları (bütçe dostu)
SELECT name, age, team_name, rating, key_passes, expected_assists, market_value_eur
FROM players
WHERE position='M' AND age <= 23 AND minutes_played >= 900
ORDER BY rating DESC;
```

## Doğrulama

```sql
SHOW TABLES;                                   -- sadece: players
SELECT COUNT(*) FROM players;                  -- toplam oyuncu-lig-sezon satırı
SELECT tournament_name, COUNT(*) FROM players GROUP BY tournament_name;
```
Süper Lig için beklenen: ~748 satır (569 oynamış + kadrolardan yedekler).
Sağlama: `ORDER BY rating DESC` ilk sıradaki oyuncu Sofascore'un kendi
sıralamasıyla örtüşmeli (ör. 25/26 Süper Lig'de Orkun Kökçü ~7.55).

## Proje durumu ve gelecek iş

**Tamamlanan (veri katmanı):** `etl/sofascore_scraper.py` + tek `players`
tablosu — çalışıyor ve doğrulandı.

**Gelecek iş (analiz katmanı — şu an PASİF):** `models/` (Model 1/2/3,
`compare_models.py`), `reports/` (`squad_analysis.py`,
`transfer_shortlist.py`), `etl/match_players.py`, `etl/fetch_real_world.py`,
`etl/load_fm_export.py`, `etl/scraper.py`, `fm_attributes.py`,
`config/weights_*.yaml` ve ilgili `tests/` dosyaları **eski FM26 tasarımından
kalmadır ve şu an çalışmaz** (kaldırılan `fm_players`/`real_world_stats`
tablolarına bağlılar). Repoda referans olarak duruyorlar; oyuncu sıralama/
öneri modelleri ileride Sofascore statlarına göre yeniden kurulacak.
