@echo off
cd /d "%~dp0..\.."
if not exist .venv python -m venv .venv
call .venv\Scripts\activate
python -m pip install --upgrade pip
pip install -r requirements-app.txt
if not exist .env copy .env.example .env
echo Setup complete. Edit .env to add an API key (optional - the offline mock works without one).
pause
