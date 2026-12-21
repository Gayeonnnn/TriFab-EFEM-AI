@echo off
chcp 65001 >nul
cd /d "%~dp0"
if exist .venv\Scripts\python.exe (
  .venv\Scripts\python apply_1218c_patch.py
) else (
  python apply_1218c_patch.py
)
pause
