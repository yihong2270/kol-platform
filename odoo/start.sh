#!/bin/bash
# Builds Odoo's settings from Railway's variables, then starts three programs in one container:
#   Caddy   the front door, on Railway's port
#   pages   Odoo with several workers. Only answers people
#   jobs    a second Odoo that does everything in the background: jobs, timed work, email. A slow answer from Claude or TikHub
#           holds up a thread here, never somebody's page
set -euo pipefail

# A mounted volume belongs to root. Hand it to the odoo user, then stop being root.
if [ "$(id -u)" = "0" ]; then
  find /var/lib/odoo ! -user odoo -exec chown -h odoo:odoo {} + || echo "InstaKOL start: some files on the volume could not be handed over"
  exec setpriv --reuid=odoo --regid=odoo --init-groups --no-new-privs "$0" "$@"
fi
export HOME=/var/lib/odoo XDG_DATA_HOME=/tmp/caddy XDG_CONFIG_HOME=/tmp/caddy

: "${PGHOST:?Set PGHOST (Railway Postgres reference variable)}"
: "${PGUSER:?Set PGUSER}"
: "${PGPASSWORD:?Set PGPASSWORD}"
: "${ODOO_MASTER_PASSWORD:?Set ODOO_MASTER_PASSWORD}"
DB_NAME="${ODOO_DB_NAME:-ittify}"

# ODOO_PROXY=0 falls back to one Odoo process for everything, listening on $PORT directly.
PROXY="${ODOO_PROXY:-1}"
JOBS_PORT=8070
if [ "$PROXY" = "1" ]; then
  HTTP_PORT=8068; HTTP_INTERFACE=127.0.0.1; WORKERS="${ODOO_WORKERS:-3}"; PAGE_CRON=0; PAGE_JOBS=0
else
  HTTP_PORT="${PORT:-8069}"; HTTP_INTERFACE=0.0.0.0; WORKERS=0; PAGE_CRON=1; PAGE_JOBS="${QUEUE_WORKERS:-3}"
fi
# Live updates use their own port only when there are worker processes.
if [ "$WORKERS" = "0" ]; then export LIVE_PORT="$HTTP_PORT"; else export LIVE_PORT=8072; fi

# What Caddy compares X-Origin-Secret with. Random until Cloudflare is connected, so nobody can pretend to be it.
export CLOUDFLARE_SECRET="${ORIGIN_SECRET:-$(head -c 32 /dev/urandom | base64 | tr -d '+/=')}"

# settings <file> <address> <port> <workers> <timed work> <jobs at once> <memory to restart at> <memory to stop at>
# Counting somebody's Reels and getting their pictures takes minutes, so only one of the jobs at once may do that (root.count): an ID or a plan never waits for it.
settings() {
  ( umask 077; cat > "$1" <<CONF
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
db_maxconn = 32
list_db = False
admin_passwd = ${ODOO_MASTER_PASSWORD}
proxy_mode = True
http_interface = $2
http_port = $3
gevent_port = 8072
workers = $4
max_cron_threads = $5
limit_memory_soft = $7
limit_memory_hard = $8
limit_time_cpu = 600
limit_time_real = 1200
limit_request = 4096
smtp_server = ${SMTP_SERVER:-smtp-relay.brevo.com}
smtp_port = ${SMTP_PORT:-587}
smtp_user = ${SMTP_USER:-}
smtp_password = ${SMTP_PASSWORD:-}
smtp_ssl = False
email_from = ${EMAIL_FROM:-no-reply@instakol.invalid}

[queue_job]
channels = root:$6,root.count:1
host = 127.0.0.1
port = $3
CONF
  )
}
settings /tmp/odoo.conf "$HTTP_INTERFACE" "$HTTP_PORT" "$WORKERS" "$PAGE_CRON" "$PAGE_JOBS" 805306368 1073741824
# One process with threads counts its address space, not what it really uses, so its limits are higher.
settings /tmp/jobs.conf 127.0.0.1 "$JOBS_PORT" 0 2 "${QUEUE_WORKERS:-3}" 2684354560 3221225472

ODOO="odoo -c /tmp/odoo.conf -d ${DB_NAME}"

# 1. Install the module if this database doesn't have it yet; otherwise update it (new code on each deploy).
STATE=$(PGPASSWORD="$PGPASSWORD" psql -h "$PGHOST" -p "${PGPORT:-5432}" -U "$PGUSER" -d "$DB_NAME" -Atc \
  "select state from ir_module_module where name = 'ittify_kol'" 2>/dev/null || true)
if [ "$STATE" != "installed" ] && [ "$STATE" != "to upgrade" ]; then
  echo "InstaKOL start: module not installed in '${DB_NAME}' (state: ${STATE:-no database}); installing"
  $ODOO -i ittify_kol --without-demo=all --load-language=en_US --stop-after-init --workers=0 --max-cron-threads=0
elif [ "${ODOO_UPDATE:-1}" = "1" ]; then
  # A copy of the database from just before the update, in case a version has to be undone. The newest three are kept.
  SAFE=/var/lib/odoo/before-update; mkdir -p "$SAFE"
  if PGPASSWORD="$PGPASSWORD" pg_dump -h "$PGHOST" -p "${PGPORT:-5432}" -U "$PGUSER" --no-owner -Fc -f "$SAFE/new.part" "$DB_NAME"; then
    mv "$SAFE/new.part" "$SAFE/${DB_NAME}-$(date -u +%Y%m%d-%H%M%S).dump"
    ls -1t "$SAFE"/*.dump | tail -n +4 | xargs -r rm --
    echo "InstaKOL start: database copied before the update"
  else
    echo "InstaKOL start: no copy could be made before the update; carrying on"
  fi
  $ODOO -u ittify_kol --stop-after-init --workers=0 --max-cron-threads=0
fi

# 2. Company, theme, languages, admin password, and a try of every key that is new (a background job does that).
#    Each step only changes something when needed, so this is safe on every boot.
odoo shell -c /tmp/odoo.conf -d "${DB_NAME}" --no-http --workers=0 --log-level=info --log-handler=odoo:WARNING --log-handler=odoo.addons.ittify_kol:INFO <<'PY' || echo "setup step failed; continuing"
import os
env["kol.setup"]._setup_all()
if os.environ.get("ODOO_ADMIN_PASSWORD"):
    env["kol.setup"]._setup_admin(os.environ["ODOO_ADMIN_PASSWORD"], os.environ.get("ADMIN_RESET_TWO_STEP") == "1")
env.cr.commit()
env["kol.setup"]._check_new_keys()
env.cr.commit()
print("InstaKOL setup done")
PY

# 3. Serve. If any of them stops, stop the container so the host restarts it.
PIDS=()
trap 'kill -TERM "${PIDS[@]}" 2>/dev/null; wait; exit 0' TERM INT
if [ "$PROXY" = "1" ]; then
  caddy run --config /etc/caddy/Caddyfile --adapter caddyfile &
  PIDS+=($!)
  MALLOC_ARENA_MAX=2 odoo -c /tmp/jobs.conf -d "${DB_NAME}" &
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
  login=$(curl -s -o /dev/null -w "%{http_code}" -L -A "Mozilla/5.0 (InstaKOL start check)" -H "X-Forwarded-Proto: https" "http://127.0.0.1:${PORT:-8069}/web/login" || true)
  jobs=none
  [ "$PROXY" = "1" ] && jobs=$(curl -s -o /dev/null -w "%{http_code}" --retry 20 --retry-delay 2 --retry-connrefused "http://127.0.0.1:${JOBS_PORT}/web/health" || true)
  echo "InstaKOL front door check: /web/health ${code}, /web/login ${login} on port ${PORT:-8069} (proxy ${PROXY}, workers ${WORKERS}, jobs ${jobs}, user $(id -un))"
) &

wait -n "${PIDS[@]}" || true
echo "a process exited; stopping the container"
kill -TERM "${PIDS[@]}" 2>/dev/null || true
wait || true
exit 1
