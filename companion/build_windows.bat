@echo off
REM ==========================================================
REM  NEXUS DECK - construction du .exe et de l'installateur
REM  Prérequis : Python 3.10+ (python.org, case "Add to PATH")
REM              Inno Setup 6.3+ (jrsoftware.org) pour l'installateur
REM ==========================================================
setlocal
cd /d "%~dp0"

echo [1/3] Installation des dependances...
python -m pip install --upgrade pip || goto :err
python -m pip install -r requirements.txt pyinstaller || goto :err

echo [2/3] Construction de NexusDeck.exe...
python -m PyInstaller --noconfirm --clean nexusdeck.spec || goto :err
echo     OK : dist\NexusDeck\NexusDeck.exe

echo [3/3] Construction de l'installateur...
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
  echo     Inno Setup 6 introuvable : installe-le depuis https://jrsoftware.org/isdl.php puis relance ce fichier.
  echo     En attendant, tu peux deja lancer dist\NexusDeck\NexusDeck.exe sans installation.
  goto :end
)
"%ISCC%" ..\installer\installer.iss || goto :err
echo     OK : installer\Output\NexusDeck-Setup.exe

:end
echo.
echo Termine.
pause
exit /b 0

:err
echo.
echo ERREUR pendant la construction. Lis les messages ci-dessus.
pause
exit /b 1
