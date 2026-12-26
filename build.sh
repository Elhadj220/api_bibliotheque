#!/usr/bin/env bash
# Script de build pour Render.com
set -o errexit

pip install -r requirements.txt
python manage.py collectstatic --no-input
python manage.py migrate
# Donnees de demonstration : uniquement si demande explicitement
if [ "${SEED_DEMO_DATA:-false}" = "true" ]; then
  python manage.py seed_data
fi
