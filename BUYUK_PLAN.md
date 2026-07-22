# BÜYÜK KOŞU RUNBOOK — `tek_komut.py`

> BLUEPRINT P1→P4 (WP1.3 → WP4.3) TEK komutla, aşama aşama, kesilirse kaldığı
> yerden. Anayasa hâlâ `BLUEPRINT.md`; bu dosya sadece "nasıl koşarım + sorun
> çıkarsa ne yaparım" rehberi.

## 1. Komut sırası (kopyala-yapıştır)

PowerShell'de, her oturumda önce:

```
cd C:\Users\akgun\Documents\Python\fenerbahce-scouting
```

**Adım 1 — aşamaları gör:**
```
.\.venv\Scripts\python.exe tek_komut.py --liste
```

**Adım 2 — HIZLI UÇTAN-UCA TEST (önce mutlaka bu; ~20-40 dk):**
Süper Lig, güncel sezon, 30 maç ile TÜM aşamaları dener. Kod hatalarını ucuza yakalar.
```
.\.venv\Scripts\python.exe tek_komut.py --quick
```

**Adım 3 — TAM KOŞU (16 lig × 3 sezon; çekim toplam 12-24 saat):**
```
.\.venv\Scripts\python.exe tek_komut.py
```
- Ctrl+C güvenli; AYNI komut kaldığı yerden sürer (DB checkpoint).
- Gecelere bölmek istersen lig lig:
```
.\.venv\Scripts\python.exe tek_komut.py --sadece-lig 52,17,8
.\.venv\Scripts\python.exe tek_komut.py --sadece-lig 23,35,34,238
.\.venv\Scripts\python.exe tek_komut.py --sadece-lig 37,38,325,155
.\.venv\Scripts\python.exe tek_komut.py --sadece-lig 18,36,39,45,215
.\.venv\Scripts\python.exe tek_komut.py            # kalan her sey + analitik
```

**Adım 4 — koşu bitince Fable'a dön:** "büyük koşu bitti" de. Fable
`analytics/output/kapi_karari.md` + raporları inceler, BLUEPRINT §H'yi işler,
haftalık cron'u kurar, Artifact dashboard'u yapar.

**Haftalık güncelleme (cron kurulana kadar elle, pazartesi):**
```
.\.venv\Scripts\python.exe tek_komut.py --haftalik
```

**Temizlik (isteğe bağlı, koşudan bağımsız):**
```
.\.venv\Scripts\python.exe temizlik.py            # once DRY-RUN listesi
.\.venv\Scripts\python.exe temizlik.py --uygula   # _arsiv/<tarih>/ altina TASIR (silmez)
```

## 2. Aşamalar (WP eşlemesi)

| Aşama | WP | İş | Çıktı |
|---|---|---|---|
| S0 | — | paket + DB + şema | — |
| S1 | 1.2+ | canlı alan probe (1 maç) | oturum_ciktilari/alan_raporu.json |
| S2 | 1.3-1.4 | maç çekimi (checkpoint'li) | matches/player_matches/... tabloları |
| S3 | 1.4 | veri kalite | konsol raporu |
| S4-S8 | 2.1-2.5 | shrink, lig köprüsü, rakip düzeltme, yaş, RAPM | analytics/output/m_*.csv + *_report.md |
| S9 | 2.6 | KAPI karşılaştırması | kapi_karari.md + model_config.json |
| S10-S13 | 3.1-3.4 | takım modeli, stil, uyum, kazanma katkısı | *_report.md + team_strengths.csv |
| S14 | 4.1 | haftalık form | player_week_form tablosu |
| S15 | 4.2 | scout report v2 | scouting/output/scout_report_v2.xlsx + PDF |
| S16 | 4.3 | dashboard verisi | analytics/output/dashboard_data.json |

Script'in YAPAMADIĞI (Fable oturumu ister): haftalık cron kurulumu, Artifact
dashboard, BLUEPRINT §H işaretleme + kapı onayı, README v2 (WP4.4).

## 3. Sorun çıkarsa (Opus/Sonnet protokolü)

1. Aşama patlarsa koşu durur ve **`oturum_ciktilari/HATA_S<no>.txt`** oluşur.
   İçinde traceback + HAZIR TALİMAT var.
2. Yeni bir Opus ya da Sonnet oturumu aç, HATA dosyasının İÇERİĞİNİ komple
   yapıştır. (Talimat hangi dosyanın düzeltileceğini ve kuralları söylüyor.)
3. Model düzeltince sana `--stage S<no>` komutu verecek; onu çalıştır, koşuya
   devam et. Model seçimi: istatistik aşamaları (S4-S13) → Opus;
   çekim/rapor/altyapı (S1-S3, S14-S16) → Sonnet yeterli.

Sık durumlar:

| Belirti | Yapılacak |
|---|---|
| S2'de "gecici hata" uyarıları | Aynı komutu tekrar çalıştır (checkpoint eksikleri kapatır). Israr ederse HATA protokolü. |
| Bir kolon hep NULL (örn. korner) | `oturum_ciktilari/alan_raporu.json` aç → gerçek anahtar adını gör → Opus/Sonnet'e: "match_scraper TM_KEY_MAP/PM_STAT_MAP'te şu ADAY anahtarı bununla değiştir". Sonra `--stage S2` değil; sadece stats: matches tablosunda `UPDATE matches SET stats_fetched_at=NULL` istersen Fable'a danış. |
| 403/Cloudflare ısrarı | Farklı saatte dene; `--headful` ile tarayıcıyı izle. |
| `--quick` geçti, tam koşu istatistikte patladı | Normal (küçük→büyük veri farkı). HATA protokolü. |
| Aşamayı zorla tekrar koşmak | `.\.venv\Scripts\python.exe tek_komut.py --stage S8` |
| Her şeyi baştan işaretlemek | `tek_komut.py --reset` (DB'deki çekim DURUR, kaybolmaz) |

Modellere HER ZAMAN geçerli kurallar (HATA dosyasında da yazılı): temporal
split bozulmaz; hedef daima dış gerçek; ASCII print; scipy.sparse kalır;
`etl/sofascore_scraper.py`, `db.py`, `scouting/scout_report.py` değiştirilmez.

## 3b. v2.1 ekleri (2026-07-18)

- **S12B — FM rol profilleri** (`analytics/roles_fm.py`): ball-playing defender,
  DLP, poacher gibi FM rolleri; v1 sezon statlarından, betimsel etiket.
- **S14B — FIFA-tarzı rating** (`analytics/rating_tracker.py`): 0-100 ölçek,
  haftalık ↑/↓ delta, EMA yumuşatmalı; `player_rating_history` tablosunda birikir.
- **S12C — FM Attributes 1-100** (`analytics/attributes_fm.py`): oyuncu başına
  ölçülebilir attribute paneli (Bitiricilik, Pas, Hava Topu...); Excel
  "Attributes" sayfası + PDF kartlarda blok; FM karşılığı = puan/5.
- **S13B — Gelebilirlik** (`analytics/ulasilabilirlik.py`): MV/sözleşme/kulüp
  gücü/dk payından "Fener'e gelebilir mi" puanı; Excel "GELEBILIRLER" sayfası;
  PDF kartlar ve kazanma-katkısı senaryoları bu havuzdan.
- Dördü de (S12B/S12C/S13B/S14B) **yumuşak aşama**: patlarsa koşu DURMAZ,
  `HATA_<modul>.txt` yazılır, sonra düzeltilir.
- `--haftalik` listesine dahiller → her pazartesi rating/rol otomatik tazelenir.
- Tek başına test: `python .\tek_komut.py --stage S12B` / `--stage S14B`
- **TEK KOMUT kuralı:** kurulum bittikten sonra çıplak `python .\tek_komut.py`
  artık otomatik **GÜNCELLEME koşusudur** — son 8 günün maçlarını çeker, tüm
  analitik + raporları (rol/rating dahil) tazeler. Haftalık cron da bunu koşar.

## 3c. Git güncelleme akışı

Kod değişikliği sonrası (üretilen çıktılar/şifre .gitignore'da, girmez):
```
git add -A
git status          # .env GORUNMEMELI
git commit -m "aciklama"
git push
```

## 4. Dürüst beklentiler

- P2-P4 kodu maç verisini İLK KEZ bu koşuda görüyor → 1-2 düzeltme turu
  planın parçası, panik yok.
- `--quick` çıktısındaki istatistikler ANLAMSIZDIR (30 maç) — sadece "kod
  çalışıyor mu" testi. Gerçek sayılar tam koşudan gelir.
- Kapı kararını (hangi metrik gemiye biner) otomatik sayı verir ama SON SÖZ
  Fable incelemesinde (kapi_karari.md).
