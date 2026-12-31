#!/usr/bin/env bash
set -euo pipefail

mkdir -p /var/lib/infrix/media /var/lib/infrix/backups /var/lib/infrix/maintenance
chmod 700 /var/lib/infrix/backups

if [[ "${DB_ENGINE:-mysql}" == "mysql" ]]; then
  echo "[infrix-dev] Waiting for MariaDB at ${DB_HOST:-db}:${DB_PORT:-3306}..."
  python - <<'PY'
import os
import sys
import time
import pymysql

host = os.getenv("DB_HOST", "db")
port = int(os.getenv("DB_PORT", "3306"))
user = os.getenv("DB_USER", "infrix")
password = os.getenv("DB_PASSWORD", "infrix-dev-pass")
db = os.getenv("DB_NAME", "infrix")

for attempt in range(1, 61):
    try:
        conn = pymysql.connect(host=host, port=port, user=user, password=password, database=db, connect_timeout=3)
        conn.close()
        print(f"[infrix-dev] MariaDB is ready (attempt {attempt}).")
        sys.exit(0)
    except Exception as exc:
        if attempt == 60:
            print(f"[infrix-dev] MariaDB connection failed: {exc}", file=sys.stderr)
            sys.exit(1)
        time.sleep(1)
PY
fi

echo "[infrix-dev] Running migrations..."
python manage.py migrate --noinput

echo "[infrix-dev] Initializing preset system data..."
python manage.py initialize_system_data

if [[ -n "${INFRIX_DEV_ADMIN_USERNAME:-}" && -n "${INFRIX_DEV_ADMIN_PASSWORD:-}" ]]; then
  python - <<'PY'
import os
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
django.setup()

from django.contrib.auth import get_user_model
from django.utils import timezone
from assets.models import UserDataScope, UserSecurityProfile
from assets.organization_access import ROLE_SYSTEM_ADMIN, assign_role

User = get_user_model()
username = os.environ["INFRIX_DEV_ADMIN_USERNAME"].strip()
password = os.environ["INFRIX_DEV_ADMIN_PASSWORD"]
email = os.environ.get("INFRIX_DEV_ADMIN_EMAIL", "admin@infrix.local").strip()

if username:
    user = User.objects.filter(username=username).first()
    if user is None and not User.objects.filter(is_superuser=True).exists():
        user = User.objects.create_superuser(username=username, email=email, password=password)
        print(f"[infrix-dev] Created dev admin account: {username}")
    if user is not None and user.is_superuser:
        assign_role(target=user, role_code=ROLE_SYSTEM_ADMIN, actor=user)
        UserDataScope.objects.update_or_create(
            user=user,
            defaults={
                "global_read": True,
                "global_write": True,
                "global_stock_metrics": True,
            },
        )
        UserSecurityProfile.objects.update_or_create(
            user=user,
            defaults={
                "must_change_password": False,
                "password_changed_at": timezone.now(),
            },
        )
        print(f"[infrix-dev] Verified role, data scope and security profile for: {username}")
PY
fi

exec "$@"
