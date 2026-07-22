@echo off
chcp 65001 >nul
cd /d "%~dp0"
title FBSCOUT_PANO_LAUNCHER
echo ================================================
echo   FB-SCOUT PANO BASLATILIYOR
echo ================================================
echo.

rem Python varsa yerel sunucu ile ac (adres cubugunda localhost gorunur),
rem yoksa pano.html dosyasini dogrudan tarayicida ac (her yerde calisir).
where python >nul 2>nul
if %errorlevel%==0 (
    echo Yerel sunucu baslatiliyor: http://localhost:8777/pano.html
    start "FBSCOUT_PANO" /min python -m http.server 8777
    timeout /t 2 >nul
    start "" "http://localhost:8777/pano.html"
    echo.
    echo Pano acildi. Kapatmak icin "Pano Durdur.bat" calistir.
) else (
    echo Python bulunamadi - pano dosyasi dogrudan aciliyor...
    start "" "%~dp0pano.html"
    echo.
    echo Pano tarayicida acildi. Sekmeyi kapatarak cikabilirsin.
)
echo.
timeout /t 3 >nul
