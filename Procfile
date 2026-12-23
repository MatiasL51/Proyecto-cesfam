release: python manage.py migrate --noinput
web: python manage.py collectstatic --noinput && gunicorn motor_cesfam.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 3 --timeout 120
