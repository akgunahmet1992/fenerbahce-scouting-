# FB·SCOUT — Fenerbahçe Scouting Sistemi

Sofascore maç verisinden beslenen, kendi kendini bir **doğrulama kapısından**
geçirmiş bir scouting/transfer analiz sistemi. Sistem, 16 lig ve 3 sezona
yayılan **15.038 maç**, **465.175 oyuncu-maç kaydı** ve **249.320 olay**
(gol/asist/kart/değişiklik) üzerinden oyuncu kalitesini ölçer, haftalık
formu izler ve Fenerbahçe için transfer adayı üretir.

## Ne üretir

| Çıktı | Açıklama |
|---|---|
| Excel raporu (3 sayfa) | `Tum_Liste` (tüm oyuncular), `GELEBILIRLER` (Fener'e gelebilir filtresi), `Attributes` (FM tarzı 1-100 panel) |
| PDF scout kartları | Radar grafiği + haftalık form grafiği, marka bantlı profesyonel düzen |
| FB·SCOUT web panosu | Taktik tahtası, transfer hedefleri, Top 50, Fener formu, takım stilleri |
| Haftalık rating | FIFA tarzı 0-100 ölçek + haftadan haftaya ↑/↓ değişim (EMA yumuşatmalı) |
| Rol profilleri + attribute'lar | FM tarzı rol etiketleri (ball-playing defender, DLP, poacher...) ve ölçülebilir attribute'lar (Bitiricilik, Pas, Hava Topu... 1-100) |

## Model ve doğrulama

Bu proje bir sıralama sistemi değil, kendini **sürekli sınayan** bir modeldir.

**Kural:** her model, 2025 verisiyle 2026'yı tahmin etme sınavına girer.
Doğrulama daima *temporal split* iledir (geçmişte öğren, gelecekte test et)
ve hedef daima **dış gerçek** (bir sonraki sezonun dakika-ağırlıklı Sofascore
rating'i) — modelin kendi ürettiği bir skor asla hedef olamaz. Ham Sofascore
rating'ini geçemeyen hiçbir model gemiye binmez.

**Sonuç:** şampiyon **K2** (shrink + rakip-düzeltme + lig-köprüsü, 3 bileşen):

| Model | Test r (n=3235) |
|---|---|
| BASELINE — ham Sofascore rating | 0.4763 |
| **K2 (şampiyon)** | **0.4902** |

Fark, %95 bootstrap güven aralığında **[+0.0073, +0.0173]** — alt sınır
sıfırın üzerinde olduğundan **istatistiksel olarak anlamlı**.

Kapıyı üç mekanizma korur:
- **PARSİMONİ** — eşdeğer performansta en az bileşenli model kazanır.
- **BOOTSTRAP GA** (güven aralığı) — fark anlamlı değilse kapıdan geçilmez.
- **HİSTEREZİS** — haftalık koşuda küçük bir iyileşme yüzünden şampiyon ekseni
  zıplamaz; yeni aday, önceki şampiyonu belirgin farkla geçmeli.

## Kurulum

```powershell
cd fenerbahce-scouting
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m playwright install chromium   # tek seferlik (~150 MB)
copy .env.example .env
```

`.env` dosyasını kendi MySQL bilgilerinle doldur (`DB_HOST`, `DB_PORT`,
`DB_USER`, `DB_PASSWORD`, `DB_NAME`). **Şifre asla repoya girmez** —
`.env` `.gitignore`'dadır, yalnız `.env.example` (şifresiz şablon) izlenir.

## Kullanım

**Kurulum koşusu / güncelleme modu (tek komut):**
```powershell
.\.venv\Scripts\python.exe tek_komut.py
```
Kurulum daha bitmediyse tam koşuyu (16 lig × 3 sezon, aşama aşama, kesilirse
kaldığı yerden) başlatır. Kurulum bittikten sonra çıplak komut otomatik
**GÜNCELLEME modudur** — son 8 günün maçlarını çeker ve tüm analitiği
(rating/rol/attribute dahil) tazeler.

**Aşamaları listele:**
```powershell
.\.venv\Scripts\python.exe tek_komut.py --liste
```

**Tek bir aşamayı zorla çalıştır:**
```powershell
.\.venv\Scripts\python.exe tek_komut.py --stage S9
```

**Hızlı uçtan uca test** (Süper Lig, ~30 maç, kod hatalarını ucuza yakalar):
```powershell
.\.venv\Scripts\python.exe tek_komut.py --quick
```

**Pano üretimi ve başlatma:**
```powershell
python dashboard/pano_uret.py
```
sonra `dashboard/Pano Baslat.bat` dosyasını çalıştır.

**Paylaşım paketi:** `FB-SCOUT-Pano.zip` — `pano.html` + `Baslat`/`Durdur`
`.bat` dosyaları + `OKU.txt` içerir; alıcı bilgisayarda Python gerekmez.

**Temizlik** (kullanılmayan eski dosyaları arşivler, silmez):
```powershell
python temizlik.py            # dry-run, sadece liste
python temizlik.py --uygula   # _arsiv/<tarih>/ altına TAŞIR
```

## Otomasyon

Windows Görev Zamanlayıcı'da **"FenerbahceScouting-Haftalik"** adıyla kayıtlı
bir görev var: her pazartesi 06:00'da, PC o an kapalıysa açılınca çalışır
(`StartWhenAvailable`). Görevi yeniden kurmak gerekirse komut `BUYUK_PLAN.md`
içinde yer alır.

## Klasör haritası

| Klasör/Dosya | İçerik |
|---|---|
| `etl/` | Veri çekimi (Sofascore scraper, maç scraper) |
| `analytics/` | Modeller (shrink, lig-köprüsü, rakip-düzeltme, RAPM, rating, roller, attribute'lar) + çıktılar |
| `scouting/` | Scout raporları (Excel, PDF) |
| `dashboard/` | FB·SCOUT web panosu üretimi |
| `sql/` | Veritabanı şeması |
| `config/` | Lig/ağırlık yapılandırmaları |
| `tek_komut.py` | Tüm aşamaları (S0-S16) sırayla koşan orkestra betiği |
| `BLUEPRINT.md` | Proje anayasası — mimari, iş paketleri, durum çizelgesi |
| `BUYUK_PLAN.md` | Kullanıcı runbook'u — komut sırası ve sorun giderme |

## Dürüst sınırlar

Bu sistemin ne yapamadığını gizlemiyoruz:

- **RAPM (saha etkisi) HAM:** yarı-örneklem stabilitesi 0.383, kapı eşiği
  0.5'in altında — kapıya giremedi. Kök sebep veri kaynaklı: Sofascore eski
  maçların ilk-11/yedek ayrımını arşivden siliyor — bu veri 23/24 sezonunda
  maçların yalnız %1'inde, 24/25'te %12'sinde, 25/26'da %68'inde mevcut.
  Haftalık veri biriktikçe düzelecek.
- **Yaş eğrisi KARANTİNADA:** 3 sezonluk veri, oyuncu-içi (within-player)
  delta hesaplamak için yetersiz; zirve yaş tahmini [18,38] makul bandının
  dışına çıktığında özellik NaN'a çekiliyor — bozuk bir özellik kapıdan
  içeri asla girmez.
- **Piyasa değeri baseline'ı zayıf** (test r 0.1717) ve kısmi kapsamlı
  (n=619) — Transfermarkt eşleşmesi tüm oyuncularda yok. Güncel piyasa
  değeri bir tahmin özelliği olarak **kullanılmaz** (sızıntı olurdu);
  bunun yerine "1 yıl önceki değer" kullanılır.
- **StilFit (takım stiline uyum) yön testi %56** — rastgeleden (%50) iyi
  ama zayıf bir sinyal; kalite eksenine girmez, yalnızca betimsel yan bilgi
  olarak sunulur.
- **Tek veri kaynağı riski:** sistemin tamamı Sofascore'a bağlı; API veya
  bot-koruması değişirse boru hattı durur. Ayrıca hedef değişken de
  Sofascore'un kendi rating'i — üçüncü bir tarafın kara-kutu görüşünü
  tahmin ediyoruz, mutlak bir "gerçek" değil.
- **Kazanç mütevazı:** ham rating'e karşı yalnızca +0.014 korelasyon
  iyileşmesi. Sistemin asıl değeri istatistiksel kazançtan çok ürün
  katmanındadır: filtreler, roller, gelebilirlik puanı, sunum.

## Lisans / kullanım notu

Kişisel ve eğitim amaçlı bir projedir. Veriler halka açık istatistik
kaynaklarından (Sofascore) derlenmiştir; ticari kullanım için uygun veri
lisansı gerekir. Pano amblemi stilize bir semboldür, resmi kulüp arması
değildir.
