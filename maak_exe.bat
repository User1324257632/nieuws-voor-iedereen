@echo off
chcp 65001 >nul
echo.
echo  Nieuws voor Iedereen - programma maken
echo  =====================================
echo.
cd /d "%~dp0"
python -m pip install --upgrade pyinstaller pywebview edge-tts
if errorlevel 1 (
  echo.
  echo  Python is niet gevonden. Installeer Python via https://www.python.org
  echo  en vink tijdens de installatie "Add Python to PATH" aan.
  pause
  exit /b 1
)
python -m PyInstaller --noconfirm --onefile --windowed --collect-all webview --collect-all edge_tts --collect-data certifi --icon logo.ico --name "NieuwsVoorIedereen" nieuws_app.py
if errorlevel 1 (
  echo  Er ging iets mis bij het maken van de .exe.
  pause
  exit /b 1
)
echo.
echo  De .exe staat in de map "dist".

set ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe
if not exist "%ISCC%" set ISCC=%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe
if exist "%ISCC%" (
  echo  Installatieprogramma maken...
  "%ISCC%" installer.iss
  echo.
  echo  Klaar! Het installatieprogramma staat in de map "dist":
  echo  dist\NieuwsVoorIedereen-setup.exe
) else (
  echo  Tip: installeer Inno Setup 6 ^(gratis, https://jrsoftware.org/isinfo.php^)
  echo  om ook een installatieprogramma met snelkoppeling te maken.
)
echo.
pause
