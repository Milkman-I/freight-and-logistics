-- Native PostgreSQL 15+ bootstrap script for F&L backend.
--
-- IMPORTANT: Replace 'CHANGE_ME_STRONG_PASSWORD' before running, or rotate
-- immediately afterward with:
--   ALTER ROLE fandl_app WITH PASSWORD 'your_strong_generated_password';
--
-- Usage on Windows (native PostgreSQL 15+):
--   psql -U postgres -h 127.0.0.1 -f scripts/setup_local_postgres.sql
--   alembic upgrade head
--
-- Usage on Debian / Ubuntu VPS (PostgreSQL 15+):
--   sudo -u postgres psql -v ON_ERROR_STOP=1 -f scripts/setup_local_postgres.sql
--   cd /path/to/backend && .venv/bin/alembic upgrade head

-- 1. Create least-privilege application role (idempotent).
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'fandl_app') THEN
        CREATE ROLE fandl_app LOGIN PASSWORD 'CHANGE_ME_STRONG_PASSWORD';
    END IF;
END
$$;

-- 2. Create database owned by fandl_app (idempotent in psql via \gexec).
--    If running in a GUI client without psql meta-commands, run manually:
--      CREATE DATABASE fandl OWNER fandl_app;
--      REVOKE ALL ON DATABASE fandl FROM PUBLIC;
SELECT 'CREATE DATABASE fandl OWNER fandl_app'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'fandl')\gexec

REVOKE ALL ON DATABASE fandl FROM PUBLIC;
GRANT CONNECT ON DATABASE fandl TO fandl_app;

-- 3. Grant minimal schema privileges on public inside the fandl database.
\connect fandl

REVOKE CREATE ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO fandl_app;
