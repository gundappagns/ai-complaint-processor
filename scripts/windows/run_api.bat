@echo off
cd /d "%~dp0..\.."
call .venv\Scripts\activate
echo Open http://localhost:8000/docs
uvicorn complaint_processor.api:app --host 127.0.0.1 --port 8000
pause
