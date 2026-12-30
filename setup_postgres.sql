-- Run this script as a PostgreSQL superuser (e.g., psql -U postgres -f setup_postgres.sql)
-- Creates a fresh database and dedicated user for Khana Sansar v2.

CREATE DATABASE khana_sansar_v2;

CREATE USER khana_user WITH PASSWORD 'change_me_strong_password';

ALTER ROLE khana_user SET client_encoding TO 'utf8';
ALTER ROLE khana_user SET default_transaction_isolation TO 'read committed';
ALTER ROLE khana_user SET timezone TO 'Asia/Kathmandu';

GRANT ALL PRIVILEGES ON DATABASE khana_sansar_v2 TO khana_user;

\c khana_sansar_v2
GRANT ALL ON SCHEMA public TO khana_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO khana_user;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO khana_user;
