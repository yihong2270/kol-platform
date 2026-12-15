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
workers = ${ODOO_WORKERS:-0}
max_cron_threads = 1
# workers = 0: one process on one port, so live updates (chat, notifications) work behind Railway's single port.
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

ODOO="odoo -c /tmp/odoo.conf -d ${DB_NAME}"

# 1. Install the module on the first boot, update it on later boots (picks up new code on each deploy).
if [ "${ODOO_INIT:-0}" = "1" ]; then
  $ODOO -i ittify_kol --without-demo=all --load-language=en_US --stop-after-init
elif [ "${ODOO_UPDATE:-1}" = "1" ]; then
  $ODOO -u ittify_kol --stop-after-init
fi

# 2. Company setup (Malaysia, MYR, chart of accounts, KL time zone) and the admin password.
#    Each step only changes something when needed, so this is safe on every boot.
odoo shell -c /tmp/odoo.conf -d "${DB_NAME}" --no-http --log-level=warn <<'PY' || echo "setup step failed; continuing"
import os
env["kol.setup"]._setup_company()
if os.environ.get("ODOO_ADMIN_PASSWORD"):
    env.ref("base.user_admin").password = os.environ["ODOO_ADMIN_PASSWORD"]
    print("admin password set from ODOO_ADMIN_PASSWORD")
env.cr.commit()
print("ITTIFY setup done")
PY

# 3. Serve.
exec $ODOO
