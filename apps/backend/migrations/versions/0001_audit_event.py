"""audit.event: append-only audit trail with a SHA-256 hash chain (ADR-026).

Revision ID: 0001
Revises:
"""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE audit.event (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    seq          bigint NOT NULL UNIQUE,         -- chain position, assigned under a lock
    occurred_at  timestamptz NOT NULL,
    actor_kind   text NOT NULL CHECK (actor_kind IN ('HUMAN', 'AGENT', 'SYSTEM')),
    actor_id     text NOT NULL CHECK (actor_id <> ''),
    action       text NOT NULL CHECK (action <> ''),
    entity_type  text NOT NULL CHECK (entity_type <> ''),
    entity_id    text NOT NULL CHECK (entity_id <> ''),
    before       jsonb,
    after        jsonb,
    reason       text,
    request_id   text,
    annotations  jsonb NOT NULL DEFAULT '{}'::jsonb,
    data_origin  text NOT NULL
                 CHECK (data_origin IN ('REAL_OBSERVED', 'PUBLIC_PROXY', 'SYNTHETIC')),
    prev_hash    char(64) NOT NULL,
    hash         char(64) NOT NULL UNIQUE
);
CREATE INDEX event_entity ON audit.event (entity_type, entity_id, seq);

-- Canonical text of one event (UTC timestamp, normalised jsonb) for hashing.
CREATE FUNCTION audit.event_payload(e audit.event) RETURNS text
LANGUAGE sql IMMUTABLE AS $$
  SELECT concat_ws('|',
    e.seq::text,
    to_char(e.occurred_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    e.actor_kind, e.actor_id, e.action, e.entity_type, e.entity_id,
    coalesce(e.before::text, ''), coalesce(e.after::text, ''),
    coalesce(e.reason, ''), coalesce(e.request_id, ''),
    e.annotations::text, e.data_origin)
$$;

CREATE FUNCTION audit.event_chain() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE last_hash text; last_seq bigint;
BEGIN
  PERFORM pg_advisory_xact_lock(hashtext('audit.event chain'));
  SELECT seq, hash INTO last_seq, last_hash FROM audit.event ORDER BY seq DESC LIMIT 1;
  NEW.seq := coalesce(last_seq, 0) + 1;
  NEW.prev_hash := coalesce(last_hash, repeat('0', 64));
  NEW.hash := encode(
    sha256(convert_to(NEW.prev_hash || '|' || audit.event_payload(NEW), 'UTF8')), 'hex');
  RETURN NEW;
END $$;

CREATE TRIGGER event_chain BEFORE INSERT ON audit.event
  FOR EACH ROW EXECUTE FUNCTION audit.event_chain();

CREATE FUNCTION audit.reject_change() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'audit.event is append-only (%)', TG_OP USING ERRCODE = 'insufficient_privilege';
END $$;

CREATE TRIGGER event_no_update BEFORE UPDATE OR DELETE ON audit.event
  FOR EACH ROW EXECUTE FUNCTION audit.reject_change();
CREATE TRIGGER event_no_truncate BEFORE TRUNCATE ON audit.event
  FOR EACH STATEMENT EXECUTE FUNCTION audit.reject_change();

-- Returns the first seq whose hash does not verify, or NULL when the whole chain is intact.
CREATE FUNCTION audit.verify_chain() RETURNS bigint
LANGUAGE plpgsql STABLE AS $$
DECLARE e audit.event; expected_prev text := repeat('0', 64);
BEGIN
  FOR e IN SELECT * FROM audit.event ORDER BY seq LOOP
    IF e.prev_hash <> expected_prev
       OR e.hash <> encode(
            sha256(convert_to(e.prev_hash || '|' || audit.event_payload(e), 'UTF8')), 'hex')
    THEN
      RETURN e.seq;
    END IF;
    expected_prev := e.hash;
  END LOOP;
  RETURN NULL;
END $$;

GRANT EXECUTE ON FUNCTION audit.verify_chain() TO msa_backend_ro, msa_auditor_ro, msa_backend_rw;
"""

DOWN = r"""
DROP FUNCTION audit.verify_chain();
DROP TABLE audit.event;
DROP FUNCTION audit.reject_change();
DROP FUNCTION audit.event_chain();
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
