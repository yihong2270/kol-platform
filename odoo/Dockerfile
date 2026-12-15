# Odoo Community 18 (LGPL) with the ITTIFY KOL module, the MuK backend theme and OCA queue_job.
# Caddy (Apache-2.0) runs in the same container as the front door. Runs on Railway or any Docker host.
FROM caddy:2 AS caddy

FROM odoo:18.0

USER root
COPY --from=caddy /usr/bin/caddy /usr/local/bin/caddy
COPY odoo/Caddyfile /etc/caddy/Caddyfile
COPY odoo/start.sh /start.sh
RUN chmod +x /start.sh
COPY addons /mnt/extra-addons
USER odoo

ENTRYPOINT ["/start.sh"]
