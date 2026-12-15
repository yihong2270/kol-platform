#!/bin/bash
# Builds odoo.conf from Railway environment variables, then starts Odoo.
set -euo pipefail

: "${PGHOST:?Set PGHOST (Railway Postgres reference variable)}"
: "${PGUSER:?Set PGUSER}"
: "${PGPASSWORD:?Set PGPASSWORD}"
: "${ODOO_MASTER_PASSWORD:?Set ODOO_MASTER_PASSWORD}"
DB_NAME="${ODOO_DB_NAME:-ittify}"

cat > /tmp/odoo.conf <<CONF
[options]
addons_path = /mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
data_dir = /var/lib/odoo
db_host = ${PGHOST}
db_port = ${PGPORT:-5432}
db_user = ${PGUSER}
db_password = ${PGPASSWORD}
db_name = ${DB_NAME}
dbfilter = ^${DB_NAME}\$
list_db = False
admin_passwd = ${ODOO_MASTER_PASSWORD}
proxy_mode = True
http_port = ${PORT:-8069}
workers = ${ODOO_WORKERS:-2}
max_cron_threads = 1
limit_memory_soft = 671088640
limit_memory_hard = 805306368
limit_time_cpu = 600
limit_time_real = 1200
smtp_server = ${SMTP_SERVER:-smtp-relay.brevo.com}
smtp_port = ${SMTP_PORT:-587}
smtp_user = ${SMTP_USER:-}
smtp_password = ${SMTP_PASSWORD:-}
smtp_ssl = False
email_from = ${EMAIL_FROM:-ittify@example.com}
CONF

# Later boots: if ODOO_ADMIN_PASSWORD is set, make it the admin user's password
# (replaces the default admin/admin). Skipped on the first boot, before the database exists.
if [ "${ODOO_INIT:-0}" != "1" ] && [ -n "${ODOO_ADMIN_PASSWORD:-}" ]; then
  odoo shell -c /tmp/odoo.conf -d "${DB_NAME}" --no-http --log-level=warn <<'PY' || echo "admin password step failed; continuing"
import os
env.ref("base.user_admin").password = os.environ["ODOO_ADMIN_PASSWORD"]
env.cr.commit()
print("admin password set from ODOO_ADMIN_PASSWORD")
PY
fi

# First boot: create the database and install the module. Later boots: update the module.
if [ "${ODOO_INIT:-0}" = "1" ]; then
  exec odoo -c /tmp/odoo.conf -d "${DB_NAME}" -i ittify_kol --without-demo=all --load-language=en_US
elif [ "${ODOO_UPDATE:-1}" = "1" ]; then
  exec odoo -c /tmp/odoo.conf -d "${DB_NAME}" -u ittify_kol
else
  exec odoo -c /tmp/odoo.conf -d "${DB_NAME}"
fi
