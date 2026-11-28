@echo off
setlocal
cd /d "%~dp0"
set "PY=python"
py -3 -c "import sys" >nul 2>&1
if not errorlevel 1 set "PY=py -3"
%PY% -c "import tkinter" >nul 2>&1
if errorlevel 1 (
 echo Python 3 mit Tkinter fehlt. Bitte Python von python.org installieren.
 pause
 exit /b 1
)
%PY% -c "import PIL" >nul 2>&1
if errorlevel 1 (
 echo Pillow wird fuer die Bildpruefung benoetigt.
 choice /C JN /M "Pillow installieren"
 if errorlevel 2 exit /b 1
 %PY% -m pip install Pillow
 if errorlevel 1 (
  pause
  exit /b 1
 )
)
%PY% -c "import sys,pathlib,subprocess; p=pathlib.Path(sys.executable).with_name('pythonw.exe'); subprocess.Popen([str(p), 'nexus_rescue_gui.pyw']) if p.exists() else subprocess.Popen([sys.executable, 'nexus_rescue_gui.pyw'])"
if errorlevel 1 pause
