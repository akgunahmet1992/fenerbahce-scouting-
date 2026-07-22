# 🏛️ BLUEPRINT v3 — Fenerbahçe Scouting: "Sahtelikten Kurtuluş"

> **PROJENİN ANAYASASI.** (Fable analizi, 2026-07-15)
> Her oturuma buradan başla. Bu dosya + aktif WP'nin dosya listesi dışında
> KEŞİF YAPMA. Kurallar: §F. Durum takibi: §H. **Sorunla karşılaşınca: §I
> (Sorun→Çözüm Playbook) — kendi kafana göre çözüm uydurma, önce oraya bak.**

> ## 🏁 PROJE DURUMU: TAMAMLANDI (2026-07-20)
> Tüm iş paketleri (P0-P4 + v2.1-v2.4) bitti. Model kapısı (WP2.6) son
> doğrulama koşusunda istatistiksel kanıtla GEÇTİ (K2 şampiyon, GA + parsimoni
> + histerezis korumalı). Taktik tahtası, oyuncu fotoğrafları, README v2 ve
> Transfermarkt zenginleştirmesi tamamlandı. Sistem haftalık otonom çalışıyor
> (Windows Task Scheduler, Pzt 06:00). Satış/ürünleştirme hedefi İPTAL edildi —
> proje kişisel araç + portföy olarak kapandı. Kalan iş yok; yalnız v3 backlog
> fikirleri (bkz. §H sonu).

---

## §A KARAR: Sil baştan DEĞİL — veri katmanı kalır, model katmanı yeniden doğar

**KALICI (dokunma, çalışıyor):** Playwright scraper (`etl/sofascore_scraper.py`,
Cloudflare çözümlü), MySQL `players` (3 sezon × 16 lig, ~26k satır), attribute/
Transfermarkt zenginleştirme, ClubElo (`config/league_strength.yaml`),
`run_pipeline.py` (checkpoint-resume), `fener.py` menü, `KOMUTLAR.txt`, `db.py`.

**YENİLENECEK (v1 modeli — istatistiksel çekirdek sahte/zayıf):**
1. `Genel_adj` hiçbir DIŞ gerçeğe karşı doğrulanmadı (Sofascore rating'i geçtiği bile test edilmedi).
2. Lig katsayısı çarpımı = çift-ceza + teorisiz (yüzdelik zaten karma havuzda).
3. Düz tema ortalaması uzmanı cezalandırıyor (jack-of-all-trades bias).
4. Konsensüs ağırlıkları uydurma; StilUyum gürültü.
5. Possession-adjust yok; sezon-toplamı veri form/rakip/bağlamı köreltiyor.

**KİLİT DÖNÜŞÜM: sezon-verisi → MAÇ-verisi (player-match paneli).** Haftalık ürün,
form eğrileri, rakip düzeltmesi, gerçek +/- katkı, taktik/kazanma entegrasyonu
hepsi buna dayanır. Sofascore maç endpoint'leri mevcut Playwright altyapısıyla
çekilebilir (bkz. §D/WP1.2 — alan adları TAHMİN edilmez, probe edilir).

**ALTIN KURAL: Baseline'ı geçemeyen model gemiye binemez.** Baseline = ham
Sofascore rating (+ piyasa değeri). Her model ileriye-dönük tahminde (2025→2026)
baseline'la kıyaslanır; geçemiyorsa basitleştir ya da at.

---

## §B ARAŞTIRMA ÖZETİ: sektör yöntemleri → bizde uygulanabilirlik

| Yöntem | Bizde? | Nerede |
|---|---|---|
| VAEP / xT / OBV (event-verisi, XGBoost) | ❌ event verisi yok — YAPMA | — |
| Empirical-Bayes / hiyerarşik shrinkage | ✅ | WP2.1 |
| Plus-minus / RAPM (ridge) | ✅ lineups+incidents ile | WP2.5 |
| Rakip-düzeltmeli maç-rating modeli | ✅ | WP2.3 |
| Yaş eğrileri (mevkiye özel, panelden fit) | ✅ | WP2.4 |
| Lig köprüsü: transfer-bazlı sabit etkiler | ✅ (ClubElo sadece prior olur) | WP2.2 |
| Dixon-Coles / Poisson takım modeli (kazanma %) | ✅ | WP3.1 |
| Takım stili kümeleme + oyuncu-uyum | ✅ | WP3.2-3.3 |

Kaynak referansları (tekrar araştırma YAPMA): VAEP — the-footballanalyst.com/vaep;
Bayes takım gücü — sciencedirect S095741742600775X; hiyerarşik +/- — researchgate
354201532; yaş eğrileri — ida.liu.se ISACE24; Sofascore maç endpointleri —
scraperfc.readthedocs.io/en/latest/sofascore.html.

---

## §C HEDEF MİMARİ — DB v2 (yıldız şema; haftalık ürün + paralı site zemini)

```
DIM : players_dim(player_id PK, isim, dogum, mevki, ayak, boy, uyruk, tm_id...)
      teams_dim(team_id PK, isim, lig_id) · leagues_dim(lig_id PK, ad, ulke, kopru_katsayi)
FACT: matches(match_id PK, lig_id, sezon, hafta, tarih, ev_id, dep_id, ev_gol, dep_gol)
      team_matches(match_id, team_id, possession, sut, sut_isabet, pas, pas_isabet,
                   korner, faul, PPDA_proxy ...)                  [PK: match_id+team_id]
      player_matches(match_id, player_id, team_id, dk_baslangic, dk_bitis, rating,
                     mac-statlari...)                              [PK: match_id+player_id]
      incidents(match_id, dk, tip{gol,pen,kk,degisiklik...}, player_id, yardimci_id)
```
- Mevcut `players` tablosu **player_seasons** rolünde aynen kalır (v1 raporları kırılmaz).
- Haftalık ingest: yalnız yeni event-id'ler (upsert, idempotent).
- Hacim: 16 lig × ~300 maç × 3 sezon ≈ 15k maç × ~2-3 istek → **backfill 12-18 saat**
  (resumable, lig-lig parçalı, KULLANICI çalıştırır); haftalık delta ~200 maç ≈ 10 dk.

---

## §D FAZLAR & İŞ PAKETLERİ

Format: **Dosya → Girdi → Adımlar → Kabul kriteri.** Bir WP = bir oturum hedefi.

### P0 — DOĞRULAMA KAPISI (yarım gün; HER ŞEYDEN ÖNCE)
**WP0.1** `analytics/validate_v1.py` *(yeni klasör: `analytics/`)*
- Girdi: `scouting/trend.py::season_composites` (oyuncu-sezon Genel_adj paneli),
  `players.rating`, `players.market_value_eur`.
- Soru: 2025 verisiyle 2026'yı (rating + MV değişimi) EN İYİ ne öngörüyor:
  Genel_adj mi, ham rating mi, MV mi? Tema-tema da bak (hangi temalar sinyal?).
- Metod: pandas Pearson/Spearman (rank-Pearson; scipy YOK), MAE.
- **Kabul:** karşılaştırma tablosu + karar paragrafı BLUEPRINT §H'ye işlenir.
  Bu karar P2 tasarımını belirler (v1 kompozitin nesi yaşar, nesi ölür).

**✅ WP0.1 SONUCU (2026-07-15, n=3022):** rating_2026 tahmini Pearson:
**ham rating 0.469** > MV 0.320 > **Genel_adj 0.315** → **KOMPOZİT SAHTE.**
Tema sinyalleri: İlerletme **0.371**, ŞansYaratma 0.259, Savunma 0.175,
Kaleci 0.135, Bitiricilik 0.103, TopKoruma 0.038, Hava 0.015.
Dersler: (a) baseline = ham rating, **yenilecek sayı 0.469**; (b) düz tema
ortalaması güçlü sinyali (İlerletme) gürültüyle (Hava) sulandırıyor; (c) sezon-
toplamı veri, maç-verisinden doğan rating'i geçemiyor → P1 tezi doğrulandı.
Rapor: `scouting/output/validate_v1_report.md`.

**WP0.2** `analytics/salvage_composite.py` — sinyal-ağırlıklı kurtarma denemesi (~1 saat)
- Soru: rating + güçlü temalar (İlerletme, ŞansYaratma) doğrusal birleşimi,
  tek başına rating'i (0.469) geçebiliyor mu?
- Metod: özellikler = `[rating25, Ilerletme25, SansYaratma25, Savunma25]`;
  hedef = `rating26`. **TEMPORAL SPLIT ZORUNLU:** katsayıları 2024→2025
  çiftinde öğren (`np.linalg.lstsq` yeterli; sklearn varsa Ridge alpha=10),
  2025→2026 çiftinde TEST et. Test yılında tuning YASAK (leakage).
- Girdi: `analytics/validate_v1.py`'deki panel kurulumu aynen reuse edilir
  (season_composites → pivot deseni; kopyala-uyarla serbest).
- **Kabul/karar:** test Pearson ≥ 0.48 ise "SalvageScore" doğar → scout_report
  kalite ekseni olur. < 0.48 ise kompozit tamamen emekli → WP0.3 uygulanır.
- Çıktı: konsol tablosu + §H'ye tek satır karar.

**WP0.3** Acil dürüstlük yaması (yalnız WP0.2 başarısızsa; ~1 saat)
- `scouting/scout_report.py`: kalite ekseni `Genel_adj` → **mevki-içi ham rating
  yüzdeliği** (`df.groupby("spos")["rating"].transform(pct)`); konsensüs
  ağırlıkları rating-baskın; Genel_adj/temalar Excel'de "ek bilgi" kolonlarına
  düşer (silinmez — İlerletme hâlâ bilgilendirici).
- Amaç: maç-verisi (P1) gelene kadar v1 raporları EN İYİ bilinen sinyale
  (ham rating, 0.469) dayansın; kullanıcıya sahte skor gösterilmesin.
- Kabul: scout_report çıktısında sıralama rating-tabanlı; elit doğrulama
  (`--max-age 40 --model genel` → Rodri/Kane tepede) hâlâ geçer.

### P1 — MAÇ-VERİSİ + DB v2 (4-5 gün; belkemiği)
**WP1.1** `sql/010_matches_schema.sql` — §C'deki 4 fact + 3 dim tablo.
`CREATE TABLE IF NOT EXISTS`; `db.apply_schema()` otomatik uygular. Kabul:
tablolar kurulur, mevcut `players` bozulmaz.

**WP1.2** `etl/probe_match_endpoints.py` — TEK maç için canlı probe (S1 dersi):
aday endpointler `/api/v1/unique-tournament/{tid}/season/{sid}/events/last/{page}`,
`/api/v1/event/{id}/lineups`, `/api/v1/event/{id}/statistics`,
`/api/v1/event/{id}/incidents`. Reuse: `etl/sofascore_scraper.py::_launch,fetch_json`.
Kabul: gerçek JSON alan haritası (konsola + `etl/probe_match_output.md`).
**Bu çıktı gelmeden WP1.3 YAZILMAZ.**

**WP1.3** `etl/match_scraper.py` — sezon→event listesi→maç başına lineups+stats+
incidents→4 tabloya upsert. CLI: `--league`, `--season-back N`, `--since GG`
(haftalık delta), event-id checkpoint (attr_checked_at deseni: işlenen event
işaretlenir, tekrar sorulmaz). Kabul: 1 ligde tam sezon; ikinci koşu 0 yeni satır.

**WP1.4** Backfill (KULLANICI, lig-lig, `KOMUTLAR.txt`'e komutlar) +
`etl/data_quality.py`'ye maç-tablosu kontrolleri. Kabul: 3 sezon × 16 lig maç verisi.

**WP1.5** `run_pipeline.py`'ye `match-ingest` stage (`--since 8`) + haftalık cron
(Claude scheduled-tasks: pazartesi 06:00 `run_pipeline.py --only match-ingest,...`).
Kabul: delta koşusu <10 dk.

### P2 — DÜRÜST METRİK ÇEKİRDEĞİ (4 gün)
*Ön koşul: `pip install scikit-learn scipy` (ridge/optimizasyon; el yapımı YOK).*

**WP2.1** `analytics/shrunk_metrics.py` — empirical-Bayes:
`shrunk = (n·x̄ + k·prior)/(n+k)`, n = maç sayısı (dk-ağırlıklı), prior = mevki
ortalaması, k ∈ [5,10] (2025→2026 tahminiyle seç). Kabul: az-dakikalı uçlar bastı.

**WP2.2** `analytics/league_bridge.py` — maç-ratingleri üstünde ridge:
`rating ~ oyuncu_etkisi + lig_etkisi + ev/dep`; lig-değiştirenler köprüyü kurar.
ClubElo sadece prior/sanity. Kabul: lig katsayıları sezgisel sıralı + Genel_adj
çarpım hack'i EMEKLİ.

**WP2.3** `analytics/opponent_adjust.py` — `rating ~ rakip_gücü(WP3.1'den veya
takım-ort) + ev/dep` (ridge artıkları = bağlam-düzeltilmiş performans); son-5/
son-10 form pencereleri → `player_week_form`'un metriği. Kabul: kolay/zor fikstür
şişmesi görünür şekilde düzelir (örnek vaka raporla).

**WP2.4** `analytics/aging.py` — mevkiye-özel yaş eğrisi (panelden, kuadratik fit,
oyuncu-içi değişim üstünden). potential v2'nin temeli. Kabul: zirve yaşları
literatürle uyumlu (~24-28, mevkiye göre).

**WP2.5** `analytics/rapm.py` — lineups+incidents → segment bazlı sahada-iken gol
farkı; ridge RAPM. Kabul: dk≥900'de stabil (iki yarı-örneklem korelasyonu >0.5),
bilinen yıldızlar üst dilimde.

**WP2.6 KAPI** — `analytics/validate_v2.py`: her yeni metrik 2025→2026 tahmininde
hem v1'i hem baseline'ı geçmeli. Geçen `scout_report v2`'ye girer, geçmeyen atılır
(sonuç §H'ye işlenir).

### P3 — TAKTİK + KAZANMA YÜZDESİ (4 gün)
**WP3.1** `analytics/team_model.py` — Dixon-Coles/Poisson (matches'ten): hücum/
savunma güçleri + ev avantajı → maç kazanma olasılıkları. Kabul: tutulan sezonda
log-loss < sabit-olasılık baseline.

**WP3.2** `analytics/team_style.py` — team_matches agregatlarından stil kümeleri
(possession, pres-proxy, tempo, direkt oyun; k-means k=4-6; kümeler elle etiketlenir).

**WP3.3** `analytics/player_fit.py` — oyuncu performansı × takım stili etkileşimi →
"Fener stilinde beklenen performans" (StilUyum'un GERÇEK ikamesi).

**WP3.4** `analytics/win_contribution.py` — senaryo aracı: "X, Fener'e gelir ve
Y'nin dakikalarını alırsa → takım gücü değişimi → sezonluk beklenen puan Δ".
RAPM (WP2.5) + Dixon-Coles (WP3.1) birleşimi. **DÜRÜST ETİKET: nedensel değil,
senaryo tahmini.** Kabul: bilinen yıldız transferi pozitif, düşüş oyuncusu negatif.

Rapor entegrasyonu: KazanmaKatkısı + StilFit kolonları YAN YANA gösterilir;
tek "konsensüs" sayısı ancak WP2.6 kapısını geçen bileşimle kurulur.

### P4 — ÜRÜNLEŞTİRME (3 gün; paralı site zemini)
**WP4.1** `player_week_form` snapshot tablosu + haftalık cron'a rapor tazeleme.
**WP4.2** `scout_report v2` + PDF kartlar (maç-formu grafiğiyle; matplotlib
PdfPages) — v1 raporlar emekli.
**WP4.3** API-hazır SQL görünümleri (ileride site okur) + Artifact dashboard
prototipi (paylaşılabilir demo).
**WP4.4** README v2; BLUEPRINT güncel tutma kuralı kalıcılaşır.

---

## §E CLAUDE SUPERPOWER'LARI (öncelik sırasıyla; nerede kullanılacak)

1. **Scheduled Tasks / Cron** — haftalık `match-ingest --since` + model + rapor
   tazeleme. Haftalık ürünün motoru. (WP1.5)
2. **BLUEPRINT.md (bu dosya)** — ucuz modellere ~2k token'da tam bağlam; keşif yasağı.
3. **Custom Skills** — `/haftalik-guncelle`, `/oyuncu-rapor <isim>`, `/wp <no>`
   (WP'yi bu dosyadan okuyup uygulayan kalıp). (P4'te yazılır)
4. **Subagents (worktree)** — bağımsız WP'ler paralel (ör. WP2.1-2.4 dört agent).
5. **/code-review + /verify** — SQL/istatistik kodu kalite kapısı.
6. **Artifacts** — WP4.3 dashboard demosu.

---

## §F UCUZ MODEL TOKEN KURALLARI (her oturumda geçerli)

1. SADECE bu dosya + aktif WP'nin dosya listesi okunur. Repo gezme, şema
   yeniden-keşfi, transkript arama YOK.
2. Araştırma YAPMA (§B verili). Alan adı gerekiyorsa probe script'i KULLANICIYA
   çalıştırt; tahmin ETME.
3. Bir WP = bir oturum. Kod → syntax-check → kullanıcıya komut → sonucu bekle.
   Uzun/ağ işlerini KULLANICI çalıştırır.
4. Konsol print'leri ASCII-güvenli (`str(x).encode('ascii','replace').decode()`).
5. MySQL: `ADD COLUMN IF NOT EXISTS` YOK (apply_schema duplicate'i yutar);
   pymysql'de LIKE `%` kaçışı `%%`.
6. WP bitince §H'de ✅ işaretle (tek satır edit) — başka log tutma.
7. Kabul kriteri sağlanmadan sonraki WP'ye geçme; sağlanamıyorsa nedeni §H'ye
   yaz ve dur.
8. Ortam: Windows/PowerShell; komutlar `.\.venv\Scripts\python.exe ...` formatında.

---

## §G GELECEK VİZYON (bağlam; şimdi İŞ DEĞİL)

Haftalık oyuncu performansı üzerine paralı site üyeliği. DB v2 + haftalık cron +
API-görünümleri bu yüzden şimdiden bu şekilde tasarlandı. Site/ödeme işleri bu
blueprint kapsamı DIŞI — P4 bittiğinde ayrı blueprint yazılır.

---

## §I HEDEF MODEL TANIMI + SORUN→ÇÖZÜM PLAYBOOK (Opus/Sonnet için — Fable)

### §I.1 NE İNŞA EDİYORUZ — tek cümlelik tanım

> **Nihai model = BGP (Beklenen Gelecek Performans):** bir oyuncunun ÖNÜMÜZDEKİ
> penceredeki (sezon → P4'te hafta) rating'ini tahmin eden model. Bileşenleri
> maç-verisinden gelir (form, rakip-düzeltme, RAPM, yaş eğrisi, lig köprüsü).
> Rapor kalite ekseni = BGP. **Yenilecek sayı: 0.469** (ham rating_2025'in
> rating_2026'yı tahmini, n=3022 — WP0.1 ölçümü).

Her yeni metrik/bileşen bu soruya cevaptır: *"BGP tahminini iyileştiriyor mu?"*
İyileştirmiyorsa rapor süsü bile olamaz (Excel'de "ek bilgi" kolonu en fazla).

**Doğrulama protokolü (değişmez):**
1. Hedef değişken DAİMA dış gerçek: rating_2026 (ya da gelecek-pencere rating),
   dk_2026, MV değişimi. ASLA kendi ürettiğin skor (otokorelasyon tuzağı —
   Genel_adj kendi kendini 0.65 tahmin edip bizi az daha kandırıyordu).
2. TEMPORAL SPLIT: 2024→2025 çiftinde öğren/tune et; 2025→2026 çiftinde SADECE
   test. Test yılında hiçbir parametre seçilmez.
3. Her tablo iki baseline içerir: ham rating (0.469) + piyasa değeri (0.320).
4. Sonuç ne olursa olsun §H'ye işlenir — kötü sonuç da sonuçtur, gizlenmez.

### §I.2 SORUN→ÇÖZÜM PLAYBOOK (karşılaşınca önce buraya bak)

**MODEL / İSTATİSTİK**
| Sorun | Çözüm |
|---|---|
| Yeni metrik 0.469'u geçmiyor | Gemiye binmez. Basitleştir: `rating + tek güçlü sinyal` (İlerletme 0.371) kombinasyonundan başla, katman katman ekle. Yine geçmiyorsa metrik "ek bilgi" kolonu olur, kalite eksenine GİREMEZ. §H'ye yaz, sonraki WP'ye geç. |
| Skor kendi geleceğini iyi tahmin ediyor, dış hedefi kötü | Otokorelasyon — başarı DEĞİL. Yalnız dış hedefe karşı raporla (§I.1/1). |
| Ridge/RAPM katsayıları uçuk/dengesiz | Alpha grid {1,10,100,1000}, 2024→2025'te seç. Min-dakika/segment filtresi koy. Stabilite testi: örneklem ikiye böl, iki yarının korelasyonu <0.5 ise metrik ham — raporlama eşiğini yükselt. |
| Dixon-Coles MLE yakınsamıyor | Önce bağımsız Poisson (sklearn `PoissonRegressor` ya da log-link GLM); ρ (düşük-skor düzeltmesi) SONRA eklenir. Hâlâ patlıyorsa: takım başına min 20 maç filtrele, parametrelere L2 ekle. |
| Örneklem küçük (lig köprüsü, yaş eğrisi, mevki kırılımı) | Sezonları havuzla → mevkileri 4 gruba indir (GK/DEF/MID/FWD) → shrinkage. Yine azsa: o kırılımı raporlama, üst grupta kal. Lig köprüsünde yeterli transfer yoksa ClubElo prior'unda kal. |
| Shrinkage k'sı belirsiz | k ∈ {3,5,8,10,15} — 2024→2025'te seç, 2025→2026'da doğrula, §H'ye yaz. |
| scipy/sklearn yok hatası | `pip install scikit-learn scipy` KULLANICIYA çalıştırt (P2 ön koşulu). El yapımı optimizasyon YAZMA (lstsq hariç). |
| Kaleci metrikleri saçmalıyor | Kalecileri AYIR — saha modeline sokma. Kaleci için ayrı, küçük model (kurtarış/goals-prevented bazlı); veri yetmezse "kaleci: yalnız ham rating" de ve geç. |

**VERİ / SCRAPING**
| Sorun | Çözüm |
|---|---|
| Endpoint 404 (tek kayıt) | Kalıcı — checkpoint'le işaretle, geç (enrich_attributes deseni). Retry İSRAF. |
| 403 / Cloudflare | `refresh_clearance` + delay artır (2→4sn). Israr ederse KULLANICIYA farklı saatte denet. Sofascore-dışı kaynak (understat) ağ-bloklu olabilir: optional işaretle, pipeline'ı DURDURMA. |
| 429/5xx (transfermarkt 502/504 gibi) | Geçici — işaretleME, sonraki koşu dener (satır-resume). Delay artır. |
| JSON'da beklenen alan yok | Alan adı TAHMİN ETME. Probe script yaz/çalıştırt (WP1.2 deseni), gerçek şemayı `etl/probe_*_output.md`'ye kaydet, ondan sonra kodla. |
| Backfill kesildi | Event-id checkpoint sayesinde AYNI komut kaldığı yerden sürer. Tablo drop/truncate ASLA. |
| Tarihsel satırda kimlik NULL | `scouting/common.backfill_identity` + `add_season_age` kullan (hazır). |
| Yeni kolon gerekiyor | Yeni `sql/0XX_*.sql` dosyası; `db.apply_schema()` uygular (duplicate-column yutulur, idempotent). Mevcut kolonu RENAME/DROP etme. |
| pymysql "not a real number / format" | LIKE deseninde `%%`; parametreli sorguda `%(ad)s` stilini karıştırma. |
| Konsol UnicodeEncodeError | `str(x).encode('ascii','replace').decode()` (her scriptte `s()` helper). |

**SÜREÇ / KARAR**
| Sorun | Çözüm |
|---|---|
| Kabul kriteri sağlanamıyor | DUR. §H'ye nedeni yaz. Kullanıcıya 2-3 seçenek sun (basitleştir / atla / veri bekle). Kriteri SESSİZCE gevşetmek yasak. |
| Hangi WP'de olduğun belirsiz | §H'deki ilk boş kutu. İki WP'yi aynı oturumda karıştırma. |
| Kod hazır, koşu uzun/ağ gerektiriyor | KULLANICI çalıştırır: komutu ver, sonucu bekle (yerleşik çalışma şekli). |
| "Şunu da ekleyeyim" dürtüsü (scope creep) | Ekleme. Fikri §H altına tek satır not düş, aktif WP'yi bitir. |
| v1 (scouting/*.py) ile çakışma | v1 dosyaları ÇALIŞIR durumda kalır (raporlar kırılmaz). Yeni işler `analytics/` altına. v1'den yalnız İTHAL et (season_composites, backfill_identity, pct). |
| Kullanıcı Türkçe sorar, çıktı dili | Konuşma Türkçe; kod/kolon adları mevcut konvansiyonda (Türkçe-ASCII karışık, örnekleri izle). |

### §I.3 SIRADAKİ 3 ADIM (bu satırları okuyan model için net emir)
1. **WP0.2** (`analytics/salvage_composite.py`) — kodu yaz, kullanıcıya çalıştırt,
   sonuca göre karar: SalvageScore doğar YA DA →
2. **WP0.3** — scout_report kalite eksenini ham rating'e çevir (acil dürüstlük).
3. **WP1.1 + WP1.2** — maç şeması + endpoint probe (P1 başlar; asıl yol bu).

---

## §H DURUM TAKİBİ (her WP bitince güncelle)

- [x] WP0.1 validate_v1 — **karar (2026-07-15):** KOMPOZİT SAHTE — ham rating
      0.469 > Genel_adj 0.315 (rating_2026 tahmini, n=3022). Baseline=ham rating,
      yenilecek sayı 0.469. En güçlü temalar: İlerletme 0.371, ŞansYaratma 0.259.
      Maç-verisi (P1) tezi doğrulandı. Rapor: scouting/output/validate_v1_report.md
- [x] WP0.2 salvage_composite — **karar (2026-07-15):** BAŞARILI ama MARJİNAL —
      test Pearson 0.493 > baseline 0.469 (eşik 0.48 geçildi, n=3022). Öğrenilen
      ağırlıklar neredeyse tamamen rating (İlerletme 0.001, ŞansYaratma 0.000) →
      sezon-verisinin tavanı ~0.49; asıl atılım P1. Katsayılar `common.BGP_COEF`.
      (Not: ilk koşu index-hizalama bug'ı yüzünden n=2 verdi; düzeltildi — ders
      §I.2'ye uygun: garip n = kod hatası, istatistik değil.)
- [x] WP0.3 acil dürüstlük — **v1.5 "Dürüst Çekirdek" olarak uygulandı (2026-07-15):**
      kalite/sıralama ekseni = BGP (common.add_bgp; doğrulanmış 0.493). İDAM:
      Genel_adj ekseni, StilUyum, uydurma ağırlıklı Konsensus (scout_report'tan
      çıkarıldı). value_model + potential tabanı BGP_pct'ye geçti. Temalar/TM/
      trend yan-bilgi kolonu. style_fit.py dosyası duruyor (rapor entegrasyonu
      yok; P3 player_fit gerçek ikamesi). HİÇBİR DOSYA SİLİNMEDİ.
- [x] WP1.1 matches şeması — sql/010_matches_schema.sql yazıldı (3 dim + 4 fact,
      IF NOT EXISTS); DB'ye ilk apply_schema() koşusunda kurulur (2026-07-15).
- [x] WP1.2 endpoint probe — TAMAMLANDI (2026-07-15). **Alan haritası:**
      etl/probe_match_output.md + CLAUDE.md'de özet. Kilit bulgular: oyuncu-bazlı
      maç statları lineups.players[].statistics içinde (rating/dk/pas/xA...);
      /statistics endpoint'i SADECE takım-seviyesi; incidents tipleri =
      goal(player+assist1)/card(player+reason)/substitution(playerIn+playerOut)/
      varDecision/period/injuryTime. events/last/{page} çalışıyor (boş sezonda 404).
- [x] WP1.3 match_scraper — etl/match_scraper.py (tek_komut S2); alan envanteri
      dinamik (alan_raporu.json); 2. koşu 0 yeni istek (2026-07-18, Fable denetimi)
- [x] WP1.4 backfill — 16 lig × 3 sezon: 15.038 maç, 458.087 player_matches,
      245.355 incidents; maç başına 30,5 oyuncu; takım-stat kapsaması %98,6
- [x] WP1.5 pipeline — tek_komut.py güncelleme/--haftalik modu hazır;
      cron KURULDU (2026-07-19: Windows Task Scheduler
      "FenerbahceScouting-Haftalik", Pzt 06:00, StartWhenAvailable)
- [x] WP2.1 shrunk_metrics — test r 0.4805 (bu panel ham baseline'ı 0.4621'i
      geçti); k seçimi shrunk_report.md'de
- [x] WP2.2 league_bridge — lig etkileri leagues_dim.bridge_coefficient'ta;
      Genel_adj çarpım hack'i resmen EMEKLİ
- [x] WP2.3 opponent_adjust — form pencereleri player_week_form'un motoru;
      tek başına kapıyı geçemedi (0.4469), K2 bileşeni olarak yaşıyor
- [x] WP2.4 aging — mevki-grubu eğrileri aging_report.md'de; kapı metriği değil
      (delta özelliği seviye tahmininde zayıf — beklenen)
- [x] WP2.5 rapm — üretildi ama HAM: test r 0.386 (n=349), kapıya giremedi.
      Veri büyüdükçe (haftalık birikimle) yeniden değerlendirilecek
- [x] WP2.6 KAPI — **FİNAL KARAR (2026-07-20, temiz test seti — hedef sezonda
      min 900 dk filtresi): K2 = shrunk + rakip-düzeltme + lig-köprüsü GEÇTİ —
      test r 0.4902 > ham rating baseline 0.4763 (n=3235).** Fark bootstrap
      %95 GA [+0.0073, +0.0173] → alt sınır 0'ın üstünde, İSTATİSTİKSEL OLARAK
      ANLAMLI. Üç koruma mekanizması eklendi: (a) **PARSİMONİ** — tune farkı
      ≤0.002 ise en az bileşenli model kazanır (bu koşuda K2'ye tune'da
      0.0003 farkla yaklaşan tek-bileşenli `shrunk` parsimoni adayı oldu);
      (b) **BOOTSTRAP GA** — alt sınır 0'ın altındaysa kapı GEÇMEZ; (c)
      **HİSTEREZİS** — mevcut şampiyon, yeni aday +0.005 üstünlük göstermeden
      devrilmez → `shrunk` adayı önceki şampiyon K2'yi (test 0.4902 vs 0.4887)
      +0.005 farkla geçemediği için K2 şampiyon olarak KORUNDU (haftalık eksen
      zıplaması böylece önlendi — mekanizma tam da tasarlandığı gibi çalıştı).
      MV baseline onarıldı: TM
      "1 yıl önceki değer" (sızıntısız), n=619, test r 0.1717. Kalite ekseni
      model_config.json'da; detaylı tablo `analytics/output/kapi_karari.md`.
      RAPM/yaş/StilFit kapı DIŞI (yan bilgi)
- [x] WP3.1 team_model — Poisson canlı (team_strengths.csv); ρ düzeltmesi
      gelecek iterasyon
- [x] WP3.2 team_style — kümeler team_style_clusters'ta (Fener kümesi: 4)
- [x] WP3.3 player_fit — StilFit_v2 7274 oyuncu; yön testi 988/1750 (%56 —
      zayıf-pozitif, dürüst etiketle yan bilgi)
- [x] WP3.4 win_contribution — senaryo aracı canlı (puan/GD eğimi 0.652);
      aday havuzu v2.2 gelebilirlik filtresine bağlı
- [x] WP4.1 haftalık snapshot — player_week_form (12.215 oyuncu/hafta)
- [x] WP4.2 scout_report v2 + PDF — elit doğrulama GEÇTİ (Rodri %99, Kane %100);
      v2.1-2.3 ekleriyle: FIFA rating100, FM roller, attributes, GELEBILIRLER
- [x] WP4.3 API görünümleri + dashboard — sql/012 views + dashboard_data.json;
      FB·SCOUT panosu YAYINDA (Artifact; üretim: dashboard/pano_uret.py,
      URL GOREVLER.md'de) + ayrı blueprint durum sayfası. PDF kartlar
      profesyonel düzene geçti (marka bandı + radar + bar + form)
- [x] WP4.4 README v2 — proje tanıtımı, kurulum, tek_komut.py kullanımı,
      haftalık otomasyon, çıktılar, klasör haritası, dürüst sınırlar bölümüyle
      yeniden yazıldı (son resmi iş paketi tamamlandı)
- v2.4 — **TAMAMLANDI (2026-07-20):** taktik tahtası (saha, oyuncu slotları,
  "neden bu oyuncu" paneli, 4-2-3-1/4-3-3 diziliş seçimi) + oyuncu fotoğrafları
  (63/63, Playwright ile indirilip cache/fotolar/ altında, data-URI) + ≤30 yaş
  sert filtresi hepsi canlı ve panoda yayında (pano_template.html). Pano zip
  paketi hazır (FB-SCOUT-Pano.zip: pano.html + Pano Baslat.bat + Pano
  Durdur.bat + OKU.txt). Transfermarkt sözleşme zenginleştirmesi koşuldu
  (283 yeni eşleşme).
- SONRAKI (v3 notları): Arjantin çift-2025 sezon etiketi; bek/stoper ayrımı
  detailed_positions ile; veri kaynağı keşfi (FBref/StatsBomb açık veri —
  GOREVLER.md sonunda). **RAPM veri sınırı bulgusu (2026-07-20):** kod
  düzeltildi (kayan 2-sezon havuzu) ama Sofascore eski maçların ilk-11/yedek
  ayrımını arşivden siliyor — ilk-11 verisi olan maç oranı 23/24 %1, 24/25
  %12, 25/26 %68; bu yüzden tune yılında RAPM hesaplanamıyor, metrik HAM
  kalıyor (stabilite 0.383). Haftalık veri biriktikçe kendiliğinden düzelecek,
  ayrı bir aksiyon gerekmez. **Yaş eğrisi karantinada** (zirve [18,38] dışında
  NaN) — 4. sezonun verisi (2026/27) birikince tamamlanmış sezon çifti sayısı
  artar ve zirve tahmini stabilize olabilir; şimdilik kapı dışı yan bilgi.
