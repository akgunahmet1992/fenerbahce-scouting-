# WP3.1 Poisson takim modeli raporu

Model: gol ~ atak + savunma + ev (log-link Poisson, lig-ici).
rho (dusuk-skor duzeltmesi) SONRAKI iterasyon (§I.2).

- lig 8: test log-loss 0.9987 vs baseline 1.0493 (n=272) -> GECTI
- lig 17: test log-loss 1.0203 vs baseline 1.0814 (n=306) -> GECTI
- lig 18: test log-loss 1.0875 vs baseline 1.0796 (n=467) -> gecemedi
- lig 23: test log-loss 1.0257 vs baseline 1.0864 (n=306) -> GECTI
- lig 34: test log-loss 1.0002 vs baseline 1.0584 (n=273) -> GECTI
- lig 35: test log-loss 0.9656 vs baseline 1.0698 (n=272) -> GECTI
- lig 36: test log-loss 0.9944 vs baseline 1.0760 (n=190) -> GECTI
- lig 37: test log-loss 0.9764 vs baseline 1.0670 (n=281) -> GECTI
- lig 38: test log-loss 1.0388 vs baseline 1.0857 (n=245) -> GECTI
- lig 39: test log-loss 1.0546 vs baseline 1.0756 (n=161) -> GECTI
- lig 45: test log-loss 1.1046 vs baseline 1.0869 (n=160) -> gecemedi
- lig 52: test log-loss 0.9958 vs baseline 1.0977 (n=240) -> GECTI
- lig 155: test log-loss 1.0774 vs baseline 1.0853 (n=223) -> GECTI
- lig 215: test log-loss 1.0931 vs baseline 1.1084 (n=190) -> GECTI
- lig 238: test log-loss 0.9265 vs baseline 1.0858 (n=240) -> GECTI
- lig 325: test log-loss 0.9933 vs baseline 1.0172 (n=129) -> GECTI

TOPLAM test log-loss: model 1.0223 vs baseline 1.0766 -> GECTI