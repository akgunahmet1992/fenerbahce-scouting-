# Fenerbahçe Scouting — Oturum Başlatıcı

Sofascore verisiyle Fenerbahçe için scouting/transfer analiz sistemi:
MySQL `fenerbahce` DB + Playwright scraper + istatistiksel modeller.
**Anayasa = `BLUEPRINT.md`** — bu dosya sadece hızlı giriş, tekrar etmez.

## ALTIN KURALLAR (her oturumda geçerli)

1. **Kodu SEN yazarsın, KULLANICI çalıştırır.** `ast.parse` ile syntax-check et,
   sonra PowerShell komutunu ver: `.\.venv\Scripts\python.exe <script>`.
   Uzun/ağ-gerektiren hiçbir scripti kendin çalıştırma; kullanıcı çıktıyı paylaşır.
2. **Alan adı TAHMİN etme — probe et** (S1 dersi). Doğrulanmamış endpoint/alan
   adıyla scraper yazılmaz; önce probe scripti, kullanıcı çalıştırır.
3. **Baseline'ı geçemeyen model gemiye binemez.** Baseline = ham Sofascore
   rating (2025→2026 tahmininde Pearson 0.469). Geçemiyorsa basitleştir/at.
4. **Doğrulama = temporal split** (2025'te öğren, 2026'da test), hedef DAİMA
   dış gerçek (rating_2026) — asla kendi ürettiğin skor (otokorelasyon tuzağı).
5. **ASCII-safe print:** `print(str(x).encode('ascii','replace').decode())`.
6. **1 oturum = 1 WP.** Kabul kriteri geçmeden sıradaki WP'ye geçme; geçemiyorsa
   nedenini BLUEPRINT'e not düş ve dur. WP bitince BLUEPRINT §H'de `[x]` işaretle.
7. MySQL'de `ADD COLUMN IF NOT EXISTS` yok — idempotentlik `db.apply_schema()`'nın
   duplicate-column yutma davranışıyla sağlanır.

## Oturum başında oku

SADECE `BLUEPRINT.md` (§H durum çizelgesi + aktif WP'nin tanımı) ve aktif WP'nin
dosya listesi. Repo gezme, `players` şemasını yeniden keşfetme YOK.

## Güncel durum (2026-07-20) — PROJE TAMAMLANDI

- **Tüm iş paketleri bitti (P0-P4 + v2.1-v2.4).** Sistem artık bakım/otonom
  modda: haftalık cron (Windows Task Scheduler, Pzt 06:00) veriyi güncelliyor,
  modeli yeniden koşturuyor, panoyu tazeliyor. Kalan aktif iş YOK — yalnız
  v3 backlog fikirleri (BLUEPRINT §H sonu: RAPM veri birikimi, yaş eğrisi
  4. sezon verisi, veri kaynağı keşfi).
- **Kalite ekseni (final): K2** (shrunk + rakip-düzeltme + lig-köprüsü),
  GA'lı (bootstrap %95 güven aralığı) + parsimoni + histerezis korumalı.
  Son doğrulama: test r 0.4902 > ham rating baseline 0.4763 (n=3235, temiz
  test seti — hedef sezonda min 900 dk). Fark GA [+0.0073, +0.0173] →
  istatistiksel olarak anlamlı. Detay: `analytics/output/kapi_karari.md`,
  BLUEPRINT §H/WP2.6.
- **P1-P4 veri/altyapı:** 15.038 maç / 458k oyuncu-maç DB'de. v2.1-2.3 ekleri
  canlı: FIFA rating100, FM rolleri, attributes (1-100), GELEBILIRLER filtresi.
  v2.4: taktik tahtası + oyuncu fotoğrafları (63/63) + ≤30 yaş filtresi
  panoda yayında. README v2 (WP4.4) yazıldı. Transfermarkt sözleşme
  zenginleştirmesi koşuldu (283 yeni eşleşme).
- **Satış/ürünleştirme hedefi RESMEN İPTAL edildi** (veri lisansı riski) —
  proje kişisel araç + portföy olarak kapandı. Site/ödeme fikirleri §G'de
  bağlam olarak duruyor, iş DEĞİL.
- **Oturum akışı: `tek_komut.py`** — P1→P4'ü aşama aşama (S0-S16) koşan
  orkestra; runbook `BUYUK_PLAN.md`. Aşama hatası → `oturum_ciktilari\
  HATA_S*.txt` içindeki hazır talimat Opus/Sonnet'e yapıştırılır. Yeni bir
  oturum açılırsa: BLUEPRINT.md §H'yi oku, tamamlandı durumunu doğrula,
  v3 backlog dışında iş üretme. (`YOL_HARITASI.txt` eski akış — emekli,
  silinmedi.)

## Dosya haritası (çekirdek)

- `db.py` — engine + `apply_schema()` (sql/*.sql'i sırayla, idempotent uygular)
- `etl/sofascore_scraper.py` — `_launch`, `fetch_json`, `list_seasons` (Cloudflare
  bypass; yeni scraper'lar bunları REUSE eder)
- `etl/probe_match_output.md` — WP1.2 alan haritası raporu (probe script'i işi
  bitince `_arsiv/20260722/` altına taşındı; rapor kalıcı referans)
- `tek_komut.py` + `BUYUK_PLAN.md` — orkestra + runbook (günlük kullanım burası)
- `dashboard/pano_uret.py` + `pano_template.html` — FB·SCOUT panosu üretimi
- `sql/010_matches_schema.sql` — DB v2 yıldız şema (3 dim + 4 fact)
- `scouting/common.py` — `load_players`, `add_bgp`, `pct`, `backfill_identity`
- `analytics/validate_v1.py` — doğrulama çerçevesi (temporal split deseni)

## WP1.2 doğrulanmış Sofascore maç-endpoint alan haritası (WP1.3'ün girdisi)

**Event listesi:** `/api/v1/unique-tournament/{tid}/season/{sid}/events/last/{page}`
→ `{"events": [...]}`; her event: `id`, `homeTeam/awayTeam{id,name}`,
`homeScore/awayScore`, `status.type` ("finished"), `startTimestamp`, `roundInfo`.
Başlamamış sezonda (ör. 26/27) 404 döner → önceki sezona düş.
`events/round/{n}` de çalışır (fikstür).

**Lineups:** `/api/v1/event/{eid}/lineups` → `confirmed`, `home/away{players,
formation, missingPlayers}`. **Oyuncu-bazlı maç statları BURADA:**
`players[]` = `{player{id, name, position, dateOfBirthTimestamp,
proposedMarketValueRaw{value,currency}, country}, teamId, shirtNumber, position,
substitute, statistics{...}}`. `statistics` anahtarları (maça göre değişir, .get
ile oku): `rating`, `minutesPlayed`, `totalPass`, `accuratePass`,
`expectedAssists`, `goalAssist`, `duelWon`, `touches`, `ballRecovery`,
`possessionLostCtrl`, `totalShots`, `totalLongBalls`, `accurateLongBalls`,
`saves`, `goalsPrevented`, `keeperSaveValue`, `totalProgression`,
`ballCarriesCount`... (xG alanı bu maçta görünmedi — varsa `expectedGoals`
adıyla `.get` et, TAHMİN ETME, NULL bırak.)

**Statistics:** `/api/v1/event/{eid}/statistics` → SADECE TAKIM-seviyesi:
`statistics[]` = `{period: "ALL"/"1ST"/"2ND", groups[]: {groupName,
statisticsItems[]: {key, name, homeValue, awayValue}}}`. Örn. key:
`ballPossession`. `team_matches` tablosu buradan doldurulur (period="ALL").

**Incidents:** `/api/v1/event/{eid}/incidents` → `incidents[]`, tipler:
`period`, `goal`, `varDecision`, `substitution`, `injuryTime`, `card`.
- `goal`: `player{...}`, `assist1{...}` (asistçi), `time`, `addedTime`,
  `isHome`, `incidentClass` (regular/penalty/ownGoal ayrımı burada),
  `homeScore/awayScore` (o anki skor).
- `substitution`: `playerIn{...}`, `playerOut{...}`, `time`, `injury`, `isHome`.
- `card`: `player{...}`, `reason`, `incidentClass` (yellow/red...), `rescinded`.
- `period`/`injuryTime`: oyuncu yok, atla.
Oyuncu objelerinde `id` = sofascore player id (`players_dim.player_id` ile aynı şema).
