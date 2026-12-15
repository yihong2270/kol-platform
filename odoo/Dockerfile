# Odoo Community 18 (LGPL) with the ITTIFY KOL module. Runs on Railway or any Docker host.
FROM odoo:18.0

USER root
COPY odoo/start.sh /start.sh
RUN chmod +x /start.sh
COPY addons /mnt/extra-addons
USER odoo

ENTRYPOINT ["/start.sh"]
