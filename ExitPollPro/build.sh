#!/usr/bin/env bash
set -o errexit

pip install --upgrade pip
pip install -r ../requirements.txt

python manage.py collectstatic --no-input
python manage.py migrate --no-input
python manage.py loadelection2019
python manage.py train_ml_models
