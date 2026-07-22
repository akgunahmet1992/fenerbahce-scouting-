> **TÜM GÖREVLER TAMAMLANDI (2026-07-20) — bu dosya arşiv/referans.**
> Proje kapandı; aşağıdaki bloklar artık delege edilecek iş değil, yapılanın
> kaydıdır. Yeni oturum açan model önce BLUEPRINT.md §H'ye baksın.

# GÖREVLER — KAPANIŞ (satış iptal, 2026-07-19)

**KARAR:** Ürün/satış yok. Proje kişisel araç + portföy olarak KAPATILIYOR.
Kapsam kilitli, feature creep yok. Kalan sıra:
- **K1 = Görev A** (taktik tahtası) — ✅ BİTTİ (2026-07-19, Opus). Foto dizilişi +
  "neden bu oyuncu" paneli + 4-2-3-1/4-3-3, panoda yayında (76e2b6c9...).
- **K2 = 3 bug-fix** — ✅ BİTTİ (2026-07-19, Opus): (a) panel.season_pairs
  hedef_min_dk=900 (yarım sezon hedef gürültüsü); (b) aging zirve [18,38]
  clamp + yalnız tamamlanmış sezon çiftleri; (c) league_bridge ClubElo parser
  gerçek yaml şemasına uyarlandı. **Kullanıcı doğrulaması TAMAMLANDI (2026-07-20):
  final kapı koşusu K2'yi test r 0.4902 > baseline 0.4763 (n=3235) ile GEÇTİ,
  bkz. `analytics/output/kapi_karari.md`.**
- **K3 = Görev B** (README v2 — WP4.4) — ✅ BİTTİ.
- **K4** = `temizlik.py --uygula` (kullanıcı).
- **K5** = Fable kapanış (§H tüm kutular, git push, "PROJE TAMAM").
Görev D (Transfermarkt) ve Görev E (model düzeltmeleri) de TAMAMLANDI —
detaylar aşağıdaki bloklarda.

---


Her görev bağımsız bir Opus/Sonnet oturumunda yapılır: bloğu KOMPLE kopyala,
belirtilen modele yapıştır. Ortak kurallar her bloğun içinde. Bitince
BLUEPRINT.md §H'deki ilgili satırı [x] yap.

Pano Artifact URL (görev A yayın hedefi):
https://claude.ai/code/artifact/76e2b6c9-0375-4d98-836f-d973ba74258c

---

## GÖREV A — Taktik Tahtası + foto + yaş filtresi (MODEL: OPUS)

> **DURUM: TAMAMLANDI (2026-07-19/20).** Taktik Tahtası sekmesi (saha, slot
> dizilimi, seçim algoritması, "neden bu oyuncu" paneli, 4-2-3-1/4-3-3 seçimi)
> + avat() foto fonksiyonu (63/63 oyuncu fotoğrafı) + ≤30 yaş filtresi
> pano_template.html'de canlı ve panoda yayında.

```
Fenerbahçe scouting projesi: C:\Users\akgun\Documents\Python\fenerbahce-scouting
Bu oturumda SADECE şu iş: dashboard/pano_template.html'e "Taktik Tahtası"
sekmesi + oyuncu fotoğrafı desteği + 30 yaş filtresi eklemek, üretip yayınlamak.

ÖNCE OKU (başka keşif yapma): dashboard/pano_template.html (488 satır,
tek dosya HTML+CSS+JS), dashboard/pano_uret.py, analytics/output/
dashboard_data.json'un İLK 80 satırı (alan adları için — tamamını okuma).

VERİ SÖZLEŞMESİ (dashboard_data.json): top_players[50] ve
transfer_hedefleri[30] oyuncuları şu alanları taşır: player_id, name,
pos_group (GK/DEF/MID/FWD), lig, dk, yas (yeni; null olabilir), rating100,
delta, birincil_rol, ikincil_rol, ulasilabilirlik, gelebilir, rapm90, mv,
attributes{...}, foto (yeni; "data:image/jpeg;base64,..." ya da null).
Rol anahtarları AYNEN: refleks_kaleci, libero_kaleci, top_oynayan_stoper,
stoper, cover_stoper, atak_bek, derin_oyun_kurucu, on_libero_kirici,
oyun_kurucu_10, box_to_box, kanat_orta, golcu_poacher, hedef_adam,
sahte_9_kurucu, ice_kat_eden_kanat.

YAPILACAKLAR (şablonun mevcut tasarım dilini — token'lar, sınıflar — KORU):
1. FOTO: `avat(p)` yardımcı fonksiyonu: p.foto varsa
   `<div class="avat"><img src="..." alt=""></div>`, yoksa mevcut baş-harf
   rozeti. Kart başlığı + modal başlığında kullan. CSS: .avat img
   {width:100%;height:100%;object-fit:cover;border-radius:50%;}
2. YAŞ: renderHedef havuzuna ve taktik havuzuna filtre:
   (p.yas == null || p.yas <= 30). Modal'a "Yaş" istatistiği ekle.
3. TAKTİK TAHTASI (yeni sekme, nav'da Transfer Hedefleri'nden sonra):
   - Sol: dikey futbol sahası (inline SVG çizgiler: dış çerçeve, orta yuvarlak,
     iki ceza sahası; CSS koyu-yeşil şerit zemin), üstte 4-2-3-1 / 4-3-3
     seçim chip'leri. Hücum yönü YUKARI (ST üstte, GK altta).
   - Slot dizilimi (yüzde koordinat, x soldan / y üstten):
     4-2-3-1 → GK(50,92) LB(15,74) CB1(38,80) CB2(62,80) RB(85,74)
     DM1(38,58) DM2(62,58) LW(15,36) AM(50,40) RW(85,36) ST(50,14).
     4-3-3 → GK, bekler ve stoperler aynı; DM(50,62) CM1(30,48) CM2(70,48)
     LW(15,30) ST(50,14) RW(85,30).
   - Slot rol tercihleri: GK→[refleks_kaleci,libero_kaleci]; CB'ler→
     [top_oynayan_stoper,stoper,cover_stoper]; LB/RB→[atak_bek];
     DM→[derin_oyun_kurucu,on_libero_kirici]; CM/box→[box_to_box,
     on_libero_kirici,derin_oyun_kurucu]; AM→[oyun_kurucu_10,sahte_9_kurucu];
     LW/RW→[kanat_orta,ice_kat_eden_kanat] (grup MID VEYA FWD);
     ST→[golcu_poacher,hedef_adam,sahte_9_kurucu].
   - Seçim algoritması: havuz = transfer_hedefleri (yaş filtresi uygulanmış),
     her slot için skor = rating100 + 15(birincil rol eşleşti) + 7(ikincil)
     - 6(rol eşleşmedi, sadece grup); en yüksek skorlu KULLANILMAMIŞ oyuncu
     atanır; aday yoksa slot "aday yok" gösterir. Sonraki 2 aday "alternatif"
     olarak saklanır.
   - Slot görseli: avat (46px) + altında isim etiketi (koyu yarı saydam şerit,
     beyaz yazı) + altın rol kısaltması. Seçili slot altın halka.
   - Sağ panel "NEDEN BU OYUNCU?": slota tıklayınca dolar. İçerik (veriden
     ÜRETİLİR, uydurma yok): rol uyumu cümlesi (birincil/ikincil/sadece mevki);
     rating100 + havuz içi sırası; delta ("formda: haftalık +X" yalnız
     |delta|>0.005 ise); uygunluk puanı + MV; en yüksek 3 attribute
     ("Pas 97, Uzun Pas 98, ..."); rapm90 > 0 ise "sahadayken +X gol farkı/90";
     en altta 2 alternatif isim. Dar ekranda panel sahanın altına insin.
4. ÜRET + YAYINLA: önce `python dashboard/pano_uret.py` çalıştır
   (dashboard/pano.html üretir), sonra Artifact aracıyla yayınla:
   file_path = dashboard/pano.html, url =
   https://claude.ai/code/artifact/76e2b6c9-0375-4d98-836f-d973ba74258c,
   favicon = "⚽" (DEĞİŞTİRME — aynı sayfanın güncellemesi).

KESİN KURALLAR: dış istek YOK (CSP — foto zaten data-URI); mevcut CSS
token'larını kullan (yeni renk uydurma); iki tema da çalışmalı; başka
dosyaya dokunma; bana SORU SORMA, makul varsayımı seç ve yorumla belirt.
Kullanıcı önce `python .\tek_komut.py --stage S13B` ve `--stage S16`
koşmuş olacak (yas+foto alanları dolu); değilse foto null gelir — kod
zaten baş-harf rozetine düşer, sorun değil.
```

---

## GÖREV B — README v2 (WP4.4, son resmi iş paketi) (MODEL: SONNET)

> **DURUM: TAMAMLANDI.** README.md v2 mimariye göre yeniden yazıldı (WP4.4
> kapandı) — kurulum, tek_komut.py kullanımı, haftalık otomasyon, çıktılar,
> klasör haritası ve dürüst sınırlar bölümleriyle.

```
Fenerbahçe scouting projesi: C:\Users\akgun\Documents\Python\fenerbahce-scouting
SADECE README.md'yi v2 mimariye göre yeniden yaz (WP4.4).
ÖNCE OKU: BLUEPRINT.md (özellikle §C mimari + §H final durum), BUYUK_PLAN.md,
CLAUDE.md, mevcut README.md.
İÇERİK: proje tanıtımı (FB-SCOUT: 16 lig, 460k+ oyuncu-maç, KAPI-doğrulamalı
model); kurulum (venv, requirements, playwright chromium, MySQL + .env.example);
tek_komut.py kullanımı (kurulum / güncelleme modu / --stage / --haftalik);
haftalık otomasyon (Windows Task Scheduler kurulu); çıktılar (Excel 3 sayfa,
PDF kartlar, dashboard/pano_uret.py); klasör haritası; "anayasa BLUEPRINT.md"
notu; dürüst sınırlar bölümü (RAPM ham, StilFit zayıf, xG kısmi kapsama).
KURALLAR: koşu yapma, dosya silme; bitince BLUEPRINT §H'de WP4.4'ü [x] yap.
Bana soru sorma.
```

---

## GÖREV C — 3 küçük istatistik düzeltmesi (MODEL: SONNET)

> **DURUM: TAMAMLANDI.** Üç düzeltme de uygulandı ve final kapı koşusuna
> girdi: hedef_min_dk=900 (panel.py), aging zirve [18,38] karantinası, ClubElo
> parser gerçek yaml şemasına uyarlandı — sonuçlar `kapi_karari.md`'de.

```
Fenerbahçe scouting projesi: C:\Users\akgun\Documents\Python\fenerbahce-scouting
Bu oturumda SADECE şu 3 küçük düzeltme (her biri 5-15 satır):
1. analytics/aging.py: kuadratik zirve (-b/2a) [18, 38] aralığı DIŞINDAYSA
   zirve = None ("bulunamadi") say — devam eden yarım sezonlar fit'i bozuyor
   (son koşuda DEF -1.1 çıktı). Ek olarak delta çiftlerine yalnız TAMAMLANMIŞ
   sezonları al: m = m[m["season_end"] < ps["season_end"].max()].
2. analytics/panel.py season_pairs(): hedef tarafına da min-dk koy —
   nxt seçiminde a[...dk >= min_dk...] zaten var ama 'a' iki tarafı da
   kapsıyor; sorun yarım sezon hedef gürültüsü. Fonksiyona
   hedef_min_dk=None parametresi ekle (None ise min_dk kullanılır) ve
   nxt filtresine uygula; validate_v2.py çağrısında hedef_min_dk=900 ver.
3. analytics/league_bridge.py _clubelo_map(): ÖNCE config/
   league_strength.yaml dosyasını OKU (gerçek şemayı gör), parser'ı o
   şemaya uyarla ("yaml sekli taninamadi" mesajı son koşuda düştü).
KURALLAR: temporal split bozulmaz; ASCII print korunur; her dosyayı
ast.parse ile kontrol et; kullanıcıya test komutlarını ver:
python .\tek_komut.py --stage S7   (zirveler artık mantıklı ya da None)
python .\tek_komut.py --stage S9   (KAPI tablosu yeniden)
python .\tek_komut.py --stage S5   (ClubElo Spearman satırı artık dolu)
Bana soru sorma; bitince sonuçları BLUEPRINT §H "SONRAKI" bölümüne tek
satır işle.
```

---

## GÖREV D — Sözleşme verisi doldurma (KULLANICI, komut)

> **DURUM: TAMAMLANDI.** `enrich_transfermarkt.py` koşuldu — 283 yeni eşleşme
> eklendi, gelebilirlik puanı tazelendi.

Transfermarkt sözleşme kapsaması %9 — gelebilirlik puanı Bosman bonusunu
çoğu oyuncuya veremiyor. Uzun sürer (satır-resume'lu, kesip devam edebilirsin):

```
python etl\enrich_transfermarkt.py
```

Bitince: `python .\tek_komut.py --stage S13B` (gelebilirlik tazelenir).

---

## GÖREV E — Model düzeltmeleri (MODEL: OPUS; Fable denetiminin çıktısı, 2026-07-19)

> **DURUM: TAMAMLANDI.** O2-O8 düzeltmelerinin tümü uygulandı ve final kapı
> koşusunda doğrulandı: test hijyeni (min 900 dk), MV baseline onarımı
> (n=619, test r 0.1717), RAPM kayan 2-sezon havuzu (ilk-11 arşiv sınırı
> yüzünden hâlâ HAM, stabilite 0.383 — haftalık veri birikince düzelecek),
> yaş eğrisi karantinası, GA+parsimoni+histerezis kapı kararına eklendi
> (`analytics/output/kapi_karari.md`), gelebilirlik eşiği ayarlandı, ClubElo
> parser + binom p-değeri küçük düzeltmeleri de canlı.

Fable'ın model eleştirisi 9 sorun buldu; düzeltmeler aşağıda. Görev A bittikten
SONRA, tek Opus oturumunda sırayla uygulanır.

```
Fenerbahçe scouting projesi: C:\Users\akgun\Documents\Python\fenerbahce-scouting
Bu oturumda SADECE aşağıdaki model düzeltmeleri (O2-O8). Kurallar: temporal
split bozulmaz; hedef daima dış gerçek; ASCII print; scipy.sparse kalır;
her dosya sonrası ast.parse; bana soru sorma.

O2 TEST HİJYENİ (analytics/panel.py): season_pairs()'e hedef_min_dk=None
   parametresi (None ise min_dk kullanılır); nxt (hedef) seçimine dk >=
   hedef_min_dk filtresi. shrunk_metrics ve validate_v2 çağrılarında
   hedef_min_dk=900 ver. Sebep: BR/ARJ devam eden yarım sezonları hedefi
   kirletiyor (shrink testi 0.48->0.43 düştü).

O3 MV BASELINE ONARIMI (analytics/validate_v2.py): MV baseline şu an n=0
   (tarihsel MV yok — anayasanın iki-baseline şartı fiilen ihlal). TEST çifti
   için MV = players.tm_value_1y_ago_eur (2025-ortası proxy, SIZINTISIZ).
   Güncel tm_market_value_eur KULLANMA (2026 bilgisi = sızıntı). Veri yoksa
   tabloya açık satır: "MV baseline hesaplanamadi (tarihsel MV yok)".

O4 RAPM ÖRNEKLEM ONARIMI (analytics/rapm.py): sezon-bazlı fit örneklemi
   öldürüyor (tune n=1, test n=349, stabilite 0.383). Sezon başına fit yerine
   KAYAN 2-SEZON havuzu: her season_end için o sezon + önceki sezonun
   segmentleriyle fit, metrik o season_end'e yazılır. Alpha grid
   {1000,3000,10000,30000}; feature'a min 600 dk filtresi. Stabilite hâlâ
   <0.5 ise raporda HAM etiketi kalır VE analytics/win_contribution.py
   çıktı başlığına "dusuk guven: RAPM ham" ibaresi eklenir.

O5 AGING KARANTİNASI (analytics/aging.py + validate_v2.py): zirve = -b/2a
   [18,38] dışındaysa None; delta çiftlerine yalnız TAMAMLANMIŞ sezonlar
   (m = m[m.season_end < ps.season_end.max()]). Herhangi bir grubun zirvesi
   geçersizse o grubun yas_exp_delta'sı NaN yazılır. validate_v2 K4
   kombosundan yas_exp_delta'yı çıkar (zirveler düzelene dek).

O6 BELİRSİZLİK + PARSİMONİ + HİSTEREZİS (analytics/validate_v2.py):
   (a) şampiyon-baseline test-r farkına oyuncu-bazlı bootstrap %95 GA
   (1000 yeniden örnekleme, numpy rng seed=42); KAPI "GECTI" kararı GA alt
   sınırı > 0 şartına bağlanır, tabloya GA satırı eklenir.
   (b) Parsimoni: tune-r'ı en iyiden <=0.002 geride olan adaylar arasından
   EN AZ bileşenli seçilir (K2 0.4825 vs shrunk 0.4805 farkı gürültü).
   (c) Histerezis: model_config.json'daki mevcut şampiyon, yeni adayın
   test-r'ı +0.005'ten fazla iyi olmadıkça DEĞİŞMEZ (haftalık eksen zıplaması
   önlenir); değişim/koruma kararı kapi_karari.md'ye yazılır.

O7 GELEBİLİRLİK AYARI (analytics/ulasilabilirlik.py): kulüp bonusu şu an
   evrenin %97'sine gidiyor (Fener yüzdelik 97) — eşiği kulup_pct < 70 yap;
   gelebilir eşiği 50 -> 60; rapora 10'luk kovalarla puan dağılımı ekle.

O8 KÜÇÜKLER: (1) league_bridge._clubelo_map: önce config/league_strength.yaml
   dosyasını OKU, parser'ı gerçek şemaya uyarla (Spearman satırı şu an hep
   atlanıyor). (2) player_fit yön testi satırına binom p-değeri (scipy.stats
   binomtest, p=0.5'e karşı). (3) validate_v2: önceki şampiyon + test-r
   model_config.json'da saklanır, kapi_karari.md'ye "haftalık değişim"
   bölümü (önceki vs yeni).

BİTİNCE kullanıcıya test komutlarını ver:
python .\tek_komut.py --stage S4    (shrink — temiz hedefle)
python .\tek_komut.py --stage S7    (zirveler mantıklı ya da None)
python .\tek_komut.py --stage S8    (RAPM: n ve stabilite arttı mı)
python .\tek_komut.py --stage S9    (KAPI: GA'lı tablo + histerezis)
python .\tek_komut.py --stage S13B  (gelebilir sayısı düştü mü)
Çıktılar Fable'a gösterilir (kapi_karari.md incelemesi Fable'da).
```

## Veri kaynağı keşfi (backlog — şimdilik NOT)

- **FBref** (soccerdata paketi zaten kurulu) — pas ağları/SCA gibi ek metrikler.
- **StatsBomb Open Data** (GitHub, ücretsiz) — sınırlı ligde EVENT verisi;
  BLUEPRINT §B'deki "VAEP yapılamaz" kısıtını kısmen açabilir.
- **Understat** xG — etl/enrich_understat.py mevcut, ağ-bloklu olabilir (optional).
Bunlar ayrı bir Fable oturumunda değerlendirilecek; şimdi İŞ DEĞİL.
