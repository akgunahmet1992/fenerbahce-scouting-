# WP2.6 KAPI — validate_v2 karar tablosu

Hedef: bir sonraki sezonun dk-agirlikli mac-rating'i (dis gercek).
Tune = 2024->2025 (secim burada) | Test = 2025->2026 (yalniz rapor).
Tarihsel referans (players-tablosu paneli): ham 0.469, MV 0.320, BGP 0.493.

| metrik | tune r | test r |
|---|---|---|
| BASELINE ham rating (dk-agirlikli)     | 0.5292 (n=3744) | 0.4621 (n=4018) |
| BASELINE piyasa degeri                 |   -   (n=   0) |   -   (n=   0) |
| BASELINE BGP v1.5 (yaklasik)           | 0.5213 (n=3290) | 0.4482 (n=4009) |
| shrunk (WP2.1)                         | 0.5344 (n=3744) | 0.4805 (n=4018) |
| lig-koprusu rating (WP2.2)             | 0.5208 (n=3744) | 0.4570 (n=4018) |
| rakip-duzeltmeli (WP2.3)               | 0.5177 (n=3744) | 0.4469 (n=4018) |
| yas beklenen-delta (WP2.4)             | 0.0144 (n=3744) | 0.1167 (n=4018) |
| RAPM (WP2.5)                           |   -   (n=   1) | 0.3856 (n= 349) |
| K1: shrunk + rakip-duzeltme            | 0.5344 (n=3744) | 0.4818 (n=4018) |
| K2: K1 + lig-koprusu                   | 0.5350 (n=3744) | 0.4825 (n=4018) |

## KARAR: GECTI
- sampiyon (tune'da secildi): K2: K1 + lig-koprusu
- test r = 0.4825 vs en iyi baseline test r = 0.4621
- kalite ekseni model_config.json'a yazildi (S15 bunu okur).
- Bu dosya Fable ile incelenecek; BLUEPRINT §H'ye karar oradan islenir.