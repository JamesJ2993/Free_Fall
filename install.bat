@echo off
rem One-time setup: creates a Python environment and installs Freefall's parts.
cd /d "%~dp0"
py -3.12 -m venv .venv 2>nul || python -m venv .venv
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
pip install -r requirements.txt
python -m freefall --check
echo.
echo Setup finished. Double-click run.bat to start Freefall.
pause
