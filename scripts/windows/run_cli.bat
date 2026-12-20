@echo off
cd /d "%~dp0..\.."
call .venv\Scripts\activate
python main.py --workers 8
python scripts\evaluate.py
pause
