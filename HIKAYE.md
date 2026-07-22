# Modelimi Kendi Testimde Öldürdüm

*Bir futbol scouting sistemi kurma hikâyesi — ve öğrendiğim tek şeyin
"iyi model kurmak" değil, "kötü modeli fark etmek" olduğu.*

---

## 1. Yanlış hayalle başladım

Football Manager 26 verisiyle Fenerbahçe'ye oyuncu bulan bir sistem yapacaktım.
Planı yaptım, şemayı çizdim, kodu yazmaya başladım. Sonra fark ettim: FM26'nın
veri editörü bende yok. Yani projenin dayandığı veri **hiçbir zaman elime
geçmeyecekti**.

İlk ders buymuş: *veri kaynağını doğrulamadan mimari kurma.*

Sofascore'un gerçek maç verisine döndüm. Cloudflare koruması düz `requests`
isteklerini kesiyordu; çözüm gerçek bir tarayıcıyı (Playwright) sürüp JSON'u
sayfanın kendi JavaScript bağlamından çekmek oldu. Veri akmaya başladı.

## 2. Güzel görünen bir yalan

Elimde 26 bin oyuncu-sezon satırı vardı. Bir kompozit skor kurdum: temalara
ayır (bitiricilik, şans yaratma, savunma...), lig gücüyle çarp, ağırlıklı
ortalama al. Çıktı gayet ikna ediciydi. Tablolar güzeldi, isimler mantıklıydı.

Sonra basit bir soru sordum:

> **Bu skor gerçekten işe yarıyor mu?**

Testi kurdum: 2025 verisiyle 2026'yı tahmin et. Hedef, modelin kendi ürettiği
bir şey değil, **dış gerçek** olmalıydı — oyuncunun bir sonraki sezonki gerçek
performansı.

Sonuç:

| Tahmin edici | Korelasyon |
|---|---|
| Ham Sofascore rating | **0.469** |
| Piyasa değeri | 0.320 |
| **Benim kompozit skorum** | **0.315** |

Kurduğum şey, hiçbir şey yapmamaktan — sadece Sofascore'un hazır puanına
bakmaktan — **daha kötüydü**.

O günün notu şu satırla anayasaya girdi:

> **Baseline'ı geçemeyen model gemiye binemez.**

Kompoziti sildim.

## 3. Teşhis: veri yeterince derin değildi

Sezon toplamları, maçtan doğan bir puanı yenemiyordu. Çünkü sezon toplamı
formu, rakip zorluğunu, bağlamı düzleştiriyor. Çözüm daha akıllı formül değil,
**daha derin veri** olmalıydı: maç maç.

Üç günde 16 ligin 3 sezonu çekildi:

- **15.038 maç**
- **465.175 oyuncu-maç kaydı**
- **249.320 olay** (gol, kart, değişiklik)

Çekim 12+ saat sürdü ve birkaç kez kesildi. Checkpoint mimarisi sayesinde her
seferinde aynı komut kaldığı yerden devam etti; sıfır veri kaybı.

## 4. Bu sefer önce kapıyı kurdum

Yeni modeli yazmadan önce **onu yargılayacak mahkemeyi** kurdum:

- Geçmişte öğren, gelecekte test et (temporal split). Test yılında parametre
  seçmek yasak.
- Hedef daima dış gerçek. Kendi ürettiğin skoru tahmin etmek kendini
  kandırmaktır (ilk kompozit tam da bunu yapıp kendini 0.65 ile "doğrulamıştı").
- Her tabloda baseline'lar görünür durur.

Sonra katmanlar geldi: az-maç düzeltmesi (empirical Bayes), rakip zorluğu
düzeltmesi, lig köprüsü (aynı oyuncunun iki ligdeki puanı farkı ölçer), yaş
eğrileri, RAPM (sahadayken gol farkı).

Ve kapı çalıştı — bazılarını **eledi**:

- **RAPM ham kaldı** (stabilite 0.383 < 0.5 eşiği). Sebebini araştırdım:
  Sofascore eski maçların ilk-11/yedek ayrımını arşivinden siliyor. 23/24
  sezonunda maçların yalnız %1'inde bu veri var. Kod kusursuz olsa da veri yok.
- **Yaş eğrisi karantinaya alındı**: 3 sezon, oyuncu-içi değişim ölçmek için
  yetersiz. Zirve yaş "-1.1" çıkınca özellik NaN'a çekildi — bozuk bir özellik
  kapıdan içeri girmesin diye.
- **Stil uyumu** %56 isabetle kaldı: rastgeleden iyi, güvenilecek kadar değil.
  "Yan bilgi" etiketiyle duruyor.

## 5. Kazanç: +0.014

Nihai model (shrink + rakip düzeltmesi + lig köprüsü) ham rating'i geçti:

| | Korelasyon |
|---|---|
| Ham Sofascore rating | 0.4763 |
| **Model** | **0.4902** |

Fark: **+0.014**. Bootstrap %95 güven aralığı **[+0.0073, +0.0173]** — alt sınır
sıfırın üstünde, yani fark gerçek, gürültü değil.

Beş bin satır kod, dört gün, yarım milyon kayıt... ve kazanç 0.014.

**Ve bu, dürüst rakam.** Kirli test setiyle çalışırken 0.020 görünüyordu; devam
eden yarım sezonları hedeften temizleyince gerçek değere indi. Yükselen bir
sayıyı değil, **düşen ama doğru olan** sayıyı seçtim.

## 6. Kendime karşı üç koruma

Sistemin her hafta kendini yeniden değerlendirdiğini fark edince üç mekanizma
ekledim:

- **Parsimoni** — iki model eşdeğerse, **basit olan** kazanır. (3 bileşenli
  modelim, tek bileşenliyi 0.0003 farkla "yeniyordu". Bu fark gürültü.)
- **Bootstrap güven aralığı** — fark istatistiksel olarak anlamlı değilse
  kapı **geçilmez**. İyi görünen sayı yetmez.
- **Histerezis** — her hafta şampiyon değişip rapor ekseni zıplamasın diye,
  mevcut model ancak belirgin üstünlükle devrilir.

Bunlar performansı artırmaz. **Kendimi kandırma ihtimalimi azaltır.**

## 7. Bugün

Sistem her pazartesi 06:00'da kendi kendine çalışıyor: yeni maçları çekiyor,
modelleri yeniden koşturuyor, raporları üretiyor. Çıktılar: 3 sayfalı Excel,
PDF scout kartları, ve FM tarzı bir web panosu — taktik tahtasında modelin
dizdiği ilk 11, bir oyuncuya tıklayınca **"neden bu oyuncu"** açıklaması.

README'de "Dürüst Sınırlar" diye bir bölüm var. Sistemin yapamadıklarını,
neden yapamadığını ve ne zaman düzelebileceğini tek tek yazdım.

---

## Öğrendiklerim

**1. En değerli kod, sildiğin koddur.** İlk kompozit güzel görünüyordu. Testi
yazmasaydım bugün ona güvenerek oyuncu değerlendiriyor olacaktım.

**2. Test, koddan önce yazılmalı.** İkinci turda önce mahkemeyi kurdum, sonra
sanıkları getirdim. Fark inanılmazdı — çünkü artık "beğendiğim sonucu" seçme
şansım yoktu.

**3. Küçük ve kanıtlı > büyük ve iddialı.** +0.014 mütevazı bir sayı. Ama
arkasında güven aralığı var. "Yapay zekâ ile transfer buluyorum" cümlesi daha
çok ilgi çekerdi — ve yanlış olurdu.

**4. Sınırlarını yazmak zayıflık değil.** Sistemin nerede çalışmadığını bilen
biri, ona nerede güveneceğini de bilir.

**5. Asıl değer bazen modelde değildir.** Bu projenin tahmin gücü mütevazı.
Ama ürün katmanı — gelebilirlik filtresi, rol profilleri, taktik tahtası —
gerçekten kullanışlı. Modeli dürüstçe ölçtüğüm için bunu görebildim.

---

## Teknik özet

`Python · MySQL · Playwright · scikit-learn · pandas`

- **Veri:** Sofascore maç endpoint'leri, Playwright ile Cloudflare aşımı,
  checkpoint'li ETL (kesinti güvenli)
- **Şema:** yıldız şema — 4 fact + 3 dim tablo
- **Modeller:** empirical-Bayes shrinkage, sparse ridge (lig köprüsü + RAPM),
  Poisson takım modeli, k-means stil kümeleme
- **Doğrulama:** temporal split, bootstrap GA, parsimoni, histerezis
- **Orkestra:** tek komut, 19 aşama, kesilirse kaldığı yerden devam
- **Otomasyon:** haftalık cron; Excel + PDF + web panosu çıktıları

---

## English (short version)

**I killed my own model in my own test.**

I set out to build a football scouting system. My first composite score looked
convincing — nice tables, sensible names. Then I actually tested it: predict
next season's real performance using this season's data.

Result: my composite scored **0.315**. The raw Sofascore rating — doing nothing
at all — scored **0.469**. My model was worse than the baseline.

I deleted it, and wrote the rule into the project constitution: *a model that
can't beat the baseline doesn't ship.*

The diagnosis was that season aggregates flatten form and context. So I went
deeper: 15,038 matches, 465,175 player-match records across 16 leagues and 3
seasons. This time I built the courtroom before the defendant — temporal split,
external ground truth as target, baselines visible in every table.

The final model beats the baseline: **0.4902 vs 0.4763**, with a bootstrap 95%
CI of **[+0.0073, +0.0173]** — real, not noise. The gain is **+0.014**.

Modest. But proven. And along the way the gate did its job: RAPM stayed "raw"
(the data source deletes starting-XI info for older matches), the age curve was
quarantined (3 seasons isn't enough for within-player deltas), style-fit came in
at 56% and was labeled descriptive-only.

I also added three guards against myself: **parsimony** (simpler wins when
equivalent), **bootstrap CI** (no significance, no gate), and **hysteresis** (the
champion doesn't flip on weekly noise). None of these improve accuracy — they
reduce the chance I fool myself.

The README has a section called "Honest Limits" listing everything the system
can't do and why.

**The most valuable code I wrote was the code I deleted.**
