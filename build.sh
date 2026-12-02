#!/usr/bin/env bash
# Render build: compile the React app, install Python deps, collect static, migrate.
set -o errexit

cd frontend
npm ci
npm run build
cd ../backend

pip install --upgrade pip
pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate --no-input
