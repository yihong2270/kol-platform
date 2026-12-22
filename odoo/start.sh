#!/bin/bash
# Builds odoo.conf from Railway environment variables, then starts Odoo.
set -euo pipefail

: "${PGHOST:?Set PGHOST (Railway Postgres reference variable)}"
: "${PGUSER:?Set PGUSER}"
: "${PGPASSWORD:?Set PGPASSWORD}"
: "${ODOO_MASTER_PASSWORD:?Set ODOO_MASTER_PASSWORD}"
DB_NAME="${ODOO_DB_NAME:-ittify}"

# With the proxy (default), Caddy listens on $PORT and Odoo runs several worker processes behind it.
# ODOO_PROXY=0 falls back to a single Odoo process listening on $PORT directly.
PROXY="${ODOO_PROXY:-1}"
if [ "$PROXY" = "1" ]; then
  HTTP_PORT=8068; HTTP_INTERFACE=127.0.0.1; WORKERS="${ODOO_WORKERS:-2}"
else
  HTTP_PORT="${PORT:-8069}"; HTTP_INTERFACE=0.0.0.0; WORKERS=0
fi
# Live updates use their own port only when there are worker processes.
if [ "$WORKERS" = "0" ]; then export LIVE_PORT="$HTTP_PORT"; else export LIVE_PORT=8072; fi

# What Caddy compares X-Origin-Secret with. Random until Cloudflare is connected, so nobody can pretend to be it.
export CLOUDFLARE_SECRET="${ORIGIN_SECRET:-$(head -c 32 /dev/urandom | base64 | tr -d '+/=')}"

cat > /tmp/odoo.conf <<CONF
[options]
addons_path = /mnt/extra-addons,/usr/lib/python3/dist-packages/odoo/addons
server_wide_modules = web,queue_job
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
http_interface = ${HTTP_INTERFACE}
http_port = ${HTTP_PORT}
gevent_port = 8072
workers = ${WORKERS}
max_cron_threads = 1
limit_memory_soft = 805306368
limit_memory_hard = 1073741824
limit_time_cpu = 600
limit_time_real = 1200
limit_request = 4096
smtp_server = ${SMTP_SERVER:-smtp-relay.brevo.com}
smtp_port = ${SMTP_PORT:-587}
smtp_user = ${SMTP_USER:-}
smtp_password = ${SMTP_PASSWORD:-}
smtp_ssl = False
email_from = ${EMAIL_FROM:-ittify@example.com}

[queue_job]
channels = root:${QUEUE_WORKERS:-2}
host = 127.0.0.1
port = ${HTTP_PORT}
CONF

ODOO="odoo -c /tmp/odoo.conf -d ${DB_NAME}"

# 1. Install the module if this database doesn't have it yet; otherwise update it (new code on each deploy).
STATE=$(PGPASSWORD="$PGPASSWORD" psql -h "$PGHOST" -p "${PGPORT:-5432}" -U "$PGUSER" -d "$DB_NAME" -Atc \
  "select state from ir_module_module where name = 'ittify_kol'" 2>/dev/null || true)
if [ "$STATE" != "installed" ] && [ "$STATE" != "to upgrade" ]; then
  echo "InstaKOL start: module not installed in '${DB_NAME}' (state: ${STATE:-no database}); installing"
  $ODOO -i ittify_kol --without-demo=all --load-language=en_US --stop-after-init --workers=0
elif [ "${ODOO_UPDATE:-1}" = "1" ]; then
  $ODOO -u ittify_kol --stop-after-init --workers=0
fi

# 2. Company, theme, languages, admin password, and a check of every outside service.
#    Each step only changes something when needed, so this is safe on every boot.
odoo shell -c /tmp/odoo.conf -d "${DB_NAME}" --no-http --workers=0 --log-level=info --log-handler=odoo:WARNING --log-handler=odoo.addons.ittify_kol:INFO <<'PY' || echo "setup step failed; continuing"
import os
env["kol.setup"]._setup_all()
if os.environ.get("ODOO_ADMIN_PASSWORD"):
    env["kol.setup"]._setup_admin(os.environ["ODOO_ADMIN_PASSWORD"], os.environ.get("ADMIN_RESET_TWO_STEP") == "1")
env.cr.commit()
env["kol.setup"]._check_integrations()
env.cr.commit()
print("InstaKOL setup done")
PY

# 3. Serve. If Caddy or Odoo stops, stop the container so the host restarts it.
PIDS=()
trap 'kill -TERM "${PIDS[@]}" 2>/dev/null; wait' TERM INT
if [ "$PROXY" = "1" ]; then
  caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
  PIDS+=($!)
fi
$ODOO &
PIDS+=($!)

# Once up, ask for two pages through the public port and write the result to the log.
(
  code=000
  for _ in $(seq 1 90); do
    code=$(curl -s -o /dev/null -w "%{http_code}" "http://127.0.0.1:${PORT:-8069}/web/health" || true)
    [ "$code" = "200" ] && break
    sleep 2
  done
  login=$(curl -s -o /dev/null -w "%{http_code}" -H "X-Forwarded-Proto: https" "http://127.0.0.1:${PORT:-8069}/web/login" || true)
  echo "InstaKOL front door check: /web/health ${code}, /web/login ${login} on port ${PORT:-8069} (proxy ${PROXY}, workers ${WORKERS})"
) &

wait -n "${PIDS[@]}"
echo "a process exited; stopping the container"
kill -TERM "${PIDS[@]}" 2>/dev/null
wait
exit 1
