@echo off
cd /d %~dp0
if not exist backend\.venv python -m venv backend\.venv
call backend\.venv\Scripts\activate
python -m pip install -q -r backend\requirements.txt
if not exist backend\.env copy backend\.env.example backend\.env
if not exist frontend\dist ( cd frontend && call npm install && call npm run build && cd .. )
cd backend && python app.py
