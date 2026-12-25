# Odoo Community 18 (LGPL) with the InstaKOL module, the MuK backend theme and OCA queue_job.
# Caddy (Apache-2.0) runs in the same container as the front door. Runs on Railway or any Docker host.
FROM caddy:2 AS caddy

# What reads ICs and compares faces needs newer packages than Odoo. They go in a folder of their own that only its own process looks into.
FROM odoo:18.0 AS identity
USER root
COPY odoo/identity-requirements.txt /tmp/identity-requirements.txt
RUN python3 -m pip install --no-cache-dir --no-deps --require-hashes --target /opt/identity -r /tmp/identity-requirements.txt

FROM odoo:18.0

USER root
COPY --from=caddy /usr/bin/caddy /usr/local/bin/caddy
COPY --from=identity /opt/identity /opt/identity
COPY odoo/Caddyfile /etc/caddy/Caddyfile
COPY odoo/start.sh /start.sh
RUN chmod +x /start.sh
COPY addons /mnt/extra-addons
USER odoo

ENTRYPOINT ["/start.sh"]
