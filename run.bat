@echo off
cd /d "%~dp0"
echo Deep Agent Assistant v2.2.1 (A2UI 0.8)
if not exist .venv (
    echo Creating virtual environment...
    python -m venv .venv
)
call .venv\Scripts\activate
echo Installing requirements (first time takes a few minutes)...
pip install -q -r requirements.txt
if not exist .env copy .env.example .env >nul
if not exist data\company.db python setup_data.py
echo.
echo Starting the web app - your browser will open at http://127.0.0.1:5000
echo (Open Settings to choose Groq with an API key or Ollama with a local model.)
python app.py
pause
