-- Run once on the Postgres server (Railway: Postgres > Data > Query), connected as the admin user.

-- 1. Metabase's own settings database.
CREATE DATABASE metabase;

-- 2. A read-only login that sees only the two report views (no IC numbers or bank details).
CREATE ROLE metabase_reader LOGIN PASSWORD 'change-this-password';

-- 3. Connect to the Odoo database (ittify) and run:
--    \c ittify
GRANT CONNECT ON DATABASE ittify TO metabase_reader;
GRANT USAGE ON SCHEMA public TO metabase_reader;
GRANT SELECT ON kol_report_post, kol_report_campaign TO metabase_reader;
