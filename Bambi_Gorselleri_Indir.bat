@echo off
cd /d "%~dp0"
venv\Scripts\python.exe backend\araclar\gorsel\bambi_gorsel_indir.py %*
echo.
pause
