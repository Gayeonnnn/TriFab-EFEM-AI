@echo off
chcp 65001 >nul
cd /d "%~dp0"
rem Desktop app already built: just open it
if exist TriFab_EFEM_Configurator.exe if not "%~1"=="browser" (
  rem desktop shortcut always points at THIS folder, an older version folder may have one too
  set "TF_DIR=%~dp0"
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\make_shortcut.ps1" >nul 2>&1
  start "" "%~dp0TriFab_EFEM_Configurator.exe"
  exit /b 0
)
if not exist .venv\Scripts\python.exe (
  echo [1/2] Python venv + cadquery install, first run only, 3-5 min
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt
)
.venv\Scripts\python -c "import openpyxl" 2>nul || .venv\Scripts\python -m pip install -q openpyxl
rem first time: build the desktop app (own window + TriFab icon + desktop shortcut), then open it
if not "%~1"=="browser" (
  echo Building the desktop app TriFab_EFEM_Configurator.exe, first time only, 2-3 min
  call "%~dp0build_exe.bat" nopause
  if exist TriFab_EFEM_Configurator.exe exit /b 0
  echo Desktop app build failed - opening in the browser instead
)
for /f "tokens=5" %%p in ('netstat -ano ^| findstr /r /c:"127.0.0.1:8765 .*LISTENING"') do (
  echo Closing the EFEM Configurator already running on port 8765, PID %%p
  taskkill /PID %%p /T /F >nul 2>&1
)
echo [2/2] EFEM Configurator start in the browser: http://127.0.0.1:8765
.venv\Scripts\python app.py
pause
