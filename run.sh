#!/usr/bin/env bash
# One-command start: installs deps, builds the frontend if needed, serves everything on http://localhost:5000
set -e
cd "$(dirname "$0")"
[ -d backend/.venv ] || python3 -m venv backend/.venv
source backend/.venv/bin/activate
python -m pip install -q -r backend/requirements.txt
[ -f backend/.env ] || cp backend/.env.example backend/.env
if [ ! -d frontend/dist ]; then (cd frontend && npm install && npm run build); fi
cd backend && python app.py
