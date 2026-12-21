@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ==============================================================
echo  TriFab EFEM Configurator - build the desktop app (first time)
echo ==============================================================
if not exist .venv\Scripts\python.exe (
  echo [1/4] Python venv + cadquery install, 3-5 min
  py -3.12 -m venv .venv 2>nul || python -m venv .venv
  if not exist .venv\Scripts\python.exe goto nopy
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install -r requirements.txt || goto fail
) else (
  echo [1/4] Using the existing .venv
  .venv\Scripts\python -m pip install -q -r requirements.txt || goto fail
)
echo [2/4] Window module pywebview + PyInstaller
.venv\Scripts\python -m pip install -q pywebview pyinstaller || goto fail
echo [3/4] Building TriFab_EFEM_Configurator.exe, 1-2 min
.venv\Scripts\python -m PyInstaller --noconfirm --clean --onefile --windowed --name TriFab_EFEM_Configurator --icon "%~dp0assets\app\trifab.ico" --distpath "%~dp0." --workpath "%~dp0build\pyi" --specpath "%~dp0build" "%~dp0launcher.py" || goto fail
if not exist TriFab_EFEM_Configurator.exe goto fail
echo [4/4] Desktop shortcut
set "TF_DIR=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0tools\make_shortcut.ps1"
echo.
echo Done: TriFab_EFEM_Configurator.exe + desktop shortcut "TriFab EFEM Configurator"
echo Keep the exe in this folder - it uses app.py, web and .venv next to it.
start "" "%~dp0TriFab_EFEM_Configurator.exe"
if not "%~1"=="nopause" pause
exit /b 0
:nopy
echo Python 3.12 was not found. Install Python 3.12 from python.org and run this again.
if not "%~1"=="nopause" pause
exit /b 1
:fail
echo Build failed. Please send a screenshot of this window.
echo You can still run the program in the browser: run_configurator.bat browser
if not "%~1"=="nopause" pause
exit /b 1
