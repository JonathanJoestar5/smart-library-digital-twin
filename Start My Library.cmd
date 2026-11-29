@echo off
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (python library.py --empty --db holdings.sqlite3 --port 8766 --open) else (py -3 library.py --empty --db holdings.sqlite3 --port 8766 --open)
if errorlevel 1 pause
