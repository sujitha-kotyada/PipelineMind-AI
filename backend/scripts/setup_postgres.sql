-- PipelineMind AI — Dedicated PostgreSQL User & Database Setup
-- Run locally as the PostgreSQL superuser (you will be prompted for credentials;
-- never commit passwords or paste them into chat):
--
--   psql -U postgres -f backend/scripts/setup_postgres.sql
--
-- After running, set DATABASE_URL in your local `.env`:
--   DATABASE_URL=postgresql+psycopg://pipelinemind_app:<YOUR_PASSWORD>@localhost:5432/pipelinemind

\prompt 'Enter a local password for PostgreSQL user pipelinemind_app: ' app_password

SELECT format(
    'CREATE ROLE pipelinemind_app WITH LOGIN PASSWORD %L NOSUPERUSER NOCREATEDB NOCREATEROLE',
    :'app_password'
)
WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'pipelinemind_app')
\gexec

SELECT 'CREATE DATABASE pipelinemind OWNER pipelinemind_app'
WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = 'pipelinemind')
\gexec

\connect pipelinemind

GRANT ALL PRIVILEGES ON DATABASE pipelinemind TO pipelinemind_app;
GRANT ALL ON SCHEMA public TO pipelinemind_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO pipelinemind_app;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO pipelinemind_app;
