@echo off
chcp 65001 >nul
title FBSCOUT_PANO_DURDUR
echo FB-SCOUT pano sunucusu durduruluyor...
taskkill /fi "WINDOWTITLE eq FBSCOUT_PANO*" /f >nul 2>nul
if %errorlevel%==0 (
    echo Sunucu durduruldu.
) else (
    echo Calisan sunucu bulunamadi ^(pano dogrudan dosyadan aciliyorsa
    echo tarayici sekmesini elle kapatman yeterli^).
)
timeout /t 3 >nul
