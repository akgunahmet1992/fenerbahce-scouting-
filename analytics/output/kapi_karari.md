# WP2.6 KAPI — validate_v2 karar tablosu

Hedef: bir sonraki sezonun dk-agirlikli mac-rating'i (dis gercek).
Tune = 2024->2025 (secim burada) | Test = 2025->2026 (yalniz rapor).
Hedef filtresi: hedef sezonda >= 900 dk (yarim/devam eden sezon gurultusu atildi).
MV baseline = TM '1 yil onceki deger' (guncel MV SIZINTI olurdu).
Tarihsel referans (players-tablosu paneli): ham 0.469, MV 0.320, BGP 0.493.

| metrik (* = sampiyon) | tune r | test r |
|---|---|---|
| BASELINE ham rating (dk-agirlikli)     | 0.5479 (n=3166) | 0.4763 (n=3235) |
| BASELINE piyasa degeri (1y onceki)     | 0.3633 (n= 568) | 0.1717 (n= 619) |
| BASELINE BGP v1.5 (yaklasik)           | 0.5316 (n=2788) | 0.4551 (n=3227) |
| shrunk (WP2.1)                         | 0.5529 (n=3166) | 0.4887 (n=3235) |
| lig-koprusu rating (WP2.2)             | 0.5406 (n=3166) | 0.4717 (n=3235) |
| rakip-duzeltmeli (WP2.3)               | 0.5411 (n=3166) | 0.4635 (n=3235) |
| yas beklenen-delta (WP2.4)             |   -   (n=   0) |   -   (n=   0) |
| RAPM (WP2.5)                           |   -   (n=  12) | 0.3972 (n= 516) |
| K1: shrunk + rakip-duzeltme            | 0.5530 (n=3166) | 0.4897 (n=3235) |
| K2: K1 + lig-koprusu                   * | 0.5532 (n=3166) | 0.4902 (n=3235) |

## KARAR: GECTI
- sampiyon (tune'da secildi): K2: K1 + lig-koprusu (3 bilesen)
- test r = 0.4902 vs baseline (BASELINE ham rating (dk-agirlikli)) test r = 0.4763
- fark %95 guven araligi: [+0.0073, +0.0173] -> ANLAMLI (GA alt siniri > 0)
- PARSIMONI: 'K2: K1 + lig-koprusu' tune 0.5532 ile en yuksekti ama 'shrunk (WP2.1)' (0.5529, 1 bilesen) tolerans (0.002) icinde ve daha basit -> BASIT olan secildi.
- HISTEREZIS: yeni aday 'shrunk (WP2.1)' (test 0.4887), onceki sampiyon 'K2: K1 + lig-koprusu' (test 0.4902) uzerine +0.005 esigini gecemedi -> ONCEKI SAMPIYON KORUNDU.
- kalite ekseni model_config.json'a yazildi (S15 bunu okur).
- Bu dosya Fable ile incelenecek; BLUEPRINT §H'ye karar oradan islenir.