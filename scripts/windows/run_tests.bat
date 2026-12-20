@echo off
cd /d "%~dp0..\.."
call .venv\Scripts\activate
pip install pytest httpx
python -m pytest -q
pause
