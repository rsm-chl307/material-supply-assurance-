-- Database bootstrap: roles, schemas and grants (ADR-026). Idempotent.
--
-- Run once per database by a PostgreSQL administrator (not by the application):
--   psql -v dbname=msa_dev -v app_login=msa_dev -f apps/backend/db/bootstrap.sql
-- Passwords are never set here. Set them separately and store them only in
-- ~/.config/material-supply-assurance/secrets.env (AGENTS.md §7).
--
-- Model: msa_migrator owns every schema and runs DDL through Alembic only. Application
-- access goes through NOLOGIN group roles; login roles are members of those groups.
-- No application role owns tables.

\set ON_ERROR_STOP on

-- ------------------------------------------------------------------ roles (cluster-wide)
DO $$
DECLARE r text;
BEGIN
  IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'msa_migrator') THEN
    CREATE ROLE msa_migrator LOGIN;
  END IF;
  FOREACH r IN ARRAY ARRAY[
    'msa_backend_rw', 'msa_backend_ro', 'msa_agent_rw', 'msa_auditor_ro',
    'msa_collector_rw', 'msa_gateway_rw', 'msa_indexer_rw'
  ] LOOP
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = r) THEN
      EXECUTE format('CREATE ROLE %I NOLOGIN', r);
    END IF;
  END LOOP;
END $$;

-- ------------------------------------------------------------------ database
\connect :dbname
CREATE EXTENSION IF NOT EXISTS vector;       -- pgvector (type lives in schema public)

-- Since PostgreSQL 15 the database owner owns schema public; the app login must not.
ALTER DATABASE :"dbname" OWNER TO msa_migrator;
REVOKE CREATE ON SCHEMA public FROM PUBLIC;   -- nobody creates objects in public
GRANT CONNECT ON DATABASE :"dbname" TO msa_migrator, msa_backend_rw, msa_backend_ro,
  msa_agent_rw, msa_auditor_ro, msa_collector_rw, msa_gateway_rw, msa_indexer_rw;
GRANT CREATE ON DATABASE :"dbname" TO msa_migrator;

CREATE SCHEMA IF NOT EXISTS core          AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS work          AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS audit         AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS prediction    AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS logistics     AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS logistics_api AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS llm_ledger    AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS retrieval     AUTHORIZATION msa_migrator;
CREATE SCHEMA IF NOT EXISTS agent_state   AUTHORIZATION msa_migrator;

-- Schema usage
GRANT USAGE ON SCHEMA core          TO msa_backend_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA work          TO msa_agent_rw, msa_backend_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA audit         TO msa_backend_rw, msa_backend_ro, msa_auditor_ro;
GRANT USAGE ON SCHEMA prediction    TO msa_backend_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA logistics     TO msa_collector_rw;
GRANT USAGE ON SCHEMA logistics_api TO msa_backend_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA llm_ledger    TO msa_gateway_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA retrieval     TO msa_indexer_rw, msa_backend_rw, msa_backend_ro;
GRANT USAGE ON SCHEMA agent_state   TO msa_agent_rw;

-- Default privileges for tables the migrator creates later
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA core
  GRANT SELECT, INSERT, UPDATE ON TABLES TO msa_backend_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA core
  GRANT SELECT ON TABLES TO msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA work
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO msa_agent_rw, msa_backend_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA work
  GRANT SELECT ON TABLES TO msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA audit
  GRANT SELECT, INSERT ON TABLES TO msa_backend_rw;                   -- append-only
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA audit
  GRANT SELECT ON TABLES TO msa_backend_ro, msa_auditor_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA prediction
  GRANT SELECT, INSERT ON TABLES TO msa_backend_rw;                   -- insert-only
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA prediction
  GRANT SELECT ON TABLES TO msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA logistics
  GRANT SELECT, INSERT, UPDATE ON TABLES TO msa_collector_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA logistics_api
  GRANT SELECT ON TABLES TO msa_backend_rw, msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA llm_ledger
  GRANT SELECT, INSERT, UPDATE ON TABLES TO msa_gateway_rw;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA llm_ledger
  GRANT SELECT ON TABLES TO msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA retrieval
  GRANT SELECT, INSERT ON TABLES TO msa_indexer_rw;                   -- insert-only
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA retrieval
  GRANT SELECT ON TABLES TO msa_backend_rw, msa_backend_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator IN SCHEMA agent_state
  GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO msa_agent_rw;

-- Sequences / identity columns for writers
ALTER DEFAULT PRIVILEGES FOR ROLE msa_migrator
  GRANT USAGE, SELECT ON SEQUENCES TO msa_backend_rw, msa_agent_rw, msa_collector_rw,
  msa_gateway_rw, msa_indexer_rw;

-- The application login (development) acts as the backend writer.
SELECT format('GRANT msa_backend_rw TO %I', :'app_login') \gexec
