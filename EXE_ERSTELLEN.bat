@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
echo Erstellt eine lokale Windows-EXE. Python und Internet fuer fehlende Pakete erforderlich.
choice /C JN /M "Build starten"
if errorlevel 2 exit /b 1
%PY% -m pip install Pillow pyinstaller
if errorlevel 1 goto failed
%PY% -m PyInstaller --noconfirm --clean --windowed --onefile --name NEXUS_Rescue_Check nexus_rescue_gui.pyw
if errorlevel 1 goto failed
echo Fertig: dist\NEXUS_Rescue_Check.exe
pause
exit /b 0
:failed
echo Build fehlgeschlagen.
pause
exit /b 1
