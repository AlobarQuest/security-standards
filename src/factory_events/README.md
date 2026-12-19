# factory_events — common audit-event envelope (WS-1.1)

One envelope (`factory-event/v1`, JSON Schema in `schema/`) across all factory
systems, appended to the Postgres chain of record (see "The database chain").
The chain began as a hash-chained JSONL file, `~/.factory/events.jsonl`; the
FE-5 cut-over imported it into the database and sealed it, and no command
writes or verifies a file since. Spec:
`docs/superpowers/specs/2026-07-02-ws11-audit-event-envelope-design.md`.

## CLI

    PYTHONPATH=src .venv-events/bin/python -m factory_events <cmd>

- `emit --actor A --action x.y --result success|failure|unknown --ref NAME
  [--target T] [--correlation-id C] [--evidence-json '{...}']` — append one
  direct event. Runtimes/executors declare identity by emitting with their
  registered actor id (validated against `registry/`). Refuses with
  `no chain password is set` when neither password is set.
- `verify [--against-anchor | --record-anchor]` — walk the database chain's
  hash links + schema-validate every event (see "Anchor" below for the flags).
  Refuses with `no chain password is set` when neither password is set.
- `import-file --path FILE` — replay a verified events file, in order, into an
  empty database chain in one transaction; commits only if the imported head
  equals the file's head. Connects as the append role, from
  `FACTORY_EVENTS_APPEND_PASSWORD` and the three DB settings.

## The database chain (orchestrator ADR-0055 amendment 24)

`emit` and `verify` use the Postgres chain of record, and each refuses
with `no chain password is set` when neither role's password is set. A command
that lacks a setting it needs fails and names the variable. None of them falls
back to a file. Each BWS secret holds only its role's
password (orchestrator ADR-0055 amendment 26). `factory_events.chain` builds
each connection from the password, the three settings and the role name, and
passes them to psycopg as keyword parameters, never as a URL. Values come from
the environment only and are never printed or logged.

| Variable | Secret | Used by |
|---|---|---|
| `FACTORY_EVENTS_APPEND_PASSWORD` | Yes: role `factory_events_append` | `emit`, `import-file`; `verify` when no read password is set |
| `FACTORY_EVENTS_READ_PASSWORD` | Yes: role `factory_events_read` | `verify` |
| `FACTORY_EVENTS_DB_HOST` | No | every database command; no default |
| `FACTORY_EVENTS_DB_PORT` | No | every database command; no default |
| `FACTORY_EVENTS_DB_NAME` | No | every database command; no default |
| `FACTORY_EVENTS_OWNER_DSN` | The database owner's DSN, not a BWS secret | `python -m factory_events.db_setup` |

The role names are constants in `chain.py`, beside the schema that creates
them, not settings. `FACTORY_EVENTS_APPEND_DSN`, `FACTORY_EVENTS_READ_DSN` and
`FACTORY_EVENTS_IMPORT_DSN` are retired: any command refuses while one is set,
and names it.

- **Table** (`chain_schema.sql`): `factory_events(event_id PK, seq UNIQUE,
  prev_hash UNIQUE, hash, event)`. `event` is the event's canonical JSON text,
  and `hash` uses the file's formula, so `store.walk_records` verifies both
  chains. Triggers refuse every `UPDATE`, `DELETE` and `TRUNCATE`, whatever
  the role, and an `INSERT` that doesn't link to the row before it.
- **Append** (`db.append_event`): one transaction that takes a shared advisory
  lock, reads the head, and inserts the next row. Any failure rolls back, logs
  the error's type, and raises.
- **Verify** (`db.verify`): one read-only repeatable-read transaction that
  walks every row from `seq` 1. Readers in other repositories select
  `seq, prev_hash, hash, event_id, event ORDER BY seq`.
- **Anchor**: `verify --record-anchor` checks the existing anchor, then writes
  the verified head to `$FACTORY_EVENTS_HOME/state/chain-anchor.json` on the
  verifying machine, outside the database. `verify --against-anchor` refuses a
  chain that no longer holds the anchored `(seq, hash)`.
- **Logs**: JSON records on stdout, one per append, verify or import. `emit`
  prints the bare event id as stdout's last line, and every JSON record it
  prints carries that same id.

### Set up the database (the database owner, once)

Run this by hand as an announced act. Never run it in an image build step or at
start-up:

    FACTORY_EVENTS_OWNER_DSN=... python -m factory_events.db_setup

It creates the table, its triggers, and the roles `factory_events_append` and
`factory_events_read`, with no password. Then set each role's password with
psql's `\password factory_events_append` (and `_read`), which sends only a
SCRAM verifier.

## Integration tests

The default repository gate excludes the database integration tests so
`make check` needs no Postgres. `make check-integration` runs them against
`FACTORY_TEST_DSN` when it's set (CI), or else against a throwaway
`postgres:16-alpine` container that it starts on a random local port and
removes on exit. `FACTORY_TEST_DSN` must name a superuser on a disposable
cluster: the tests create databases and roles and drop tables.

## Actor identity — the agent registry (WS-1.2)

Actors are validated against the agent-identity registry at `registry/`
(`PYTHONPATH=src python3 -m agent_registry list|authority <id>`), which
supersedes the provisional vocabulary this section used to hold. Direct emits
with an unregistered actor are rejected. See `registry/README.md` for the
authority model (ability / policy / task-authority / approval).

## Recovery

The chain of record is the database, backed up with the other Coolify databases
(vps-backup `backup.sh`). `~/.factory/` on the Mac holds the database chain's
anchor (`state/chain-anchor.json`) and the sealed pre-cut-over file.

## The nightly is retired

Until 2026-12-19 a Mac LaunchAgent, `com.devon.factory-events`, ran `adapt` each
night: it copied the high-power audit log, change-manager's events, the Mac's
conformance facts, and the portfolio scan's feed into the chain, then verified it
and recorded the anchor. The Warden retired it on 2026-12-19. It had failed since
2026-12-11 on an audit-log line whose action the event schema refuses, and its
readers, version 1's lanes, stopped on 2026-11-30. The job, its four adapters,
and `observe-run.sh` are in git history before that date.

Nothing appends to the chain on a schedule now, and nothing verifies it on one.
Run `verify` by hand when the chain's history matters. The library stays because
intent-packages' `approve` and `verify-approval`, sds-hq's `standing-approve`, and
orchestrator's image build still use it.
