@echo off
rem Build dist\Freefall\Freefall.exe yourself (GitHub Actions does this automatically).
cd /d "%~dp0"
call .venv\Scripts\activate.bat
pip install -r requirements-dev.txt
pyinstaller --noconfirm freefall.spec
echo Built: dist\Freefall\Freefall.exe
pause
