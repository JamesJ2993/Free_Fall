@echo off
rem Start Freefall from source (run install.bat once first).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
python -m freefall %*
