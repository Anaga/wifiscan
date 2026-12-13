# ingest

Subscribes to the scanner boards' MQTT messages, checks every message
against the message contract ([docs/contract.md](../../docs/contract.md))
and stores the valid ones in PostgreSQL. The `api` service reads what
ingest stores.

What it does:

- Subscribes to `<prefix>/+/scan` and `<prefix>/+/status`.
- Checks every scan against the JSON Schema (a copy of
  `docs/contract.schema.json` in `src/ingest/`, a test keeps it equal to
  the one in `docs/`), plus the rules the schema cannot express: networks
  sorted by rssi, strongest first, and the `found` / 30 rule. It also
  checks that the `id` in the payload is the board id in the topic.
  Status messages must be `online` or `offline`.
- Invalid messages are logged with the reason and the topic, counted,
  and never stored. They never stop the program.
- Valid messages go into a queue (max 10000) and a writer thread stores
  them, one transaction per message.
- Creates the tables at start if they do not exist
  (`src/ingest/schema.sql`, safe to run again). No migration tool.
- Broker or database not reachable at start, or lost later: logs the
  reason, retries every 5 s, never crashes. While the database is away,
  messages wait in the queue and are stored when it is back. If the
  queue is full, new messages are dropped and counted.
- SIGTERM or SIGINT (Ctrl+C): stops within 2 s. Messages still in the
  queue at that moment are not stored (the number is logged).
- Logs go to stdout: one line per stored message
  (`esp-3fa2 | scan #42 | 8 networks | stored`) and a summary every 60 s
  (`summary | stored 120 (+12 in 60 s) | invalid 3 (+1) | dropped 0 |
  queued 0 | last error: none`).

Run only one copy: two copies would store every message twice.

## Settings

Environment variables only. Empty means default.

| Variable        | Default                                | Meaning |
|-----------------|----------------------------------------|---------|
| `MQTT_HOST`     | `localhost`                            | broker host |
| `MQTT_PORT`     | `1883`                                 | broker port |
| `MQTT_USER`     | (empty)                                | empty -> anonymous |
| `MQTT_PASSWORD` | (empty)                                | password for `MQTT_USER` |
| `TOPIC_PREFIX`  | `wifiscan`                             | topic prefix, no `#`, `+`, leading or trailing `/` |
| `DATABASE_URL`  | `postgresql://localhost:5432/wifiscan` | `postgresql://user:password@host:5432/database` |
| `LOG_LEVEL`     | `INFO`                                 | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

The password in `DATABASE_URL` is never logged. An invalid value stops
the program at start with a clear error and exit code 2. The database
user needs the right to create tables in the database (only at the first
start) and to insert and update rows.

## Tables

Created by `src/ingest/schema.sql`. All times are when ingest received
the message, in UTC.

`boards` - one row per board, updated by every message:

| Column         | Meaning |
|----------------|---------|
| `id`           | board id, e.g. `esp-3fa2` (primary key) |
| `board`, `fw`  | board type and firmware from the last scan |
| `status`       | `online` or `offline`, from the last status message |
| `status_at`    | when the last status message arrived |
| `last_seen`    | last live message of any kind (retained status messages that the broker replays on subscribe do not count) |
| `last_scan_at` | when the last scan arrived |
| `last_seq`     | `seq` of the last scan |
| `last_found`   | `found` of the last scan |

`scans` - one row per stored scan: `id`, `board_id`, `received_at`,
`seq`, `uptime_ms`, `found`, `board`, `fw`.

`scan_networks` - one row per network in a scan: `scan_id`, `board_id`,
`received_at`, `bssid`, `ssid` (`""` for hidden), `hidden`, `rssi`,
`channel`, `enc`. `board_id` and `received_at` are copied from the scan
so the api can ask for "networks seen in the last N seconds" without a
join.

Old rows are not deleted yet.

## Run it locally

You need Python 3.14, an MQTT broker and PostgreSQL.

- Broker: install Mosquitto and start it, see
  [../fake-esp/README.md](../fake-esp/README.md).
- PostgreSQL: any local PostgreSQL 14 or newer (e.g.
  `brew install postgresql@17`, `apt install postgresql`). Create a user
  and a database, for example:

      createuser --pwprompt wifiscan        # asks for a password
      createdb --owner wifiscan wifiscan

From a fresh clone:

    git clone https://github.com/Anaga/wifiscan.git
    cd wifiscan/services/ingest
    python3.14 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cd src
    DATABASE_URL='postgresql://wifiscan:<the password>@localhost:5432/wifiscan' python -m ingest

Start one or more `fake-esp` boards in other terminals and watch the
`stored` lines. To see invalid messages being rejected, start a board
with `BAD_MSG_RATE=0.3`, or publish a sample by hand:

    mosquitto_pub -h localhost -t wifiscan/esp-3fa2/scan -f ../../../samples/invalid/unknown-enc.json

Look into the database:

    psql 'postgresql://wifiscan:<the password>@localhost:5432/wifiscan' \
      -c 'SELECT id, status, last_seen, last_seq FROM boards'

## Tests

From `services/ingest`, in the venv:

    pip install -r requirements-dev.txt
    python -m pytest
    ruff check .

The default tests need no broker and no database. They read
`docs/contract.schema.json` and `samples/` from the repository root, so
run them inside a full clone.

Tests that need PostgreSQL are marked `integration` and are skipped
unless `DATABASE_URL` is set. Each test works in its own temporary
schema and drops it afterwards, so an existing database is not touched.
The user needs the right to create schemas in the database (the owner of
the database has it):

    DATABASE_URL='postgresql://wifiscan:<the password>@localhost:5432/wifiscan' python -m pytest

Only the integration tests: add `-m integration`.

## Code layout

    src/ingest/
      __main__.py            entry point: settings, logging, start
      config.py              settings from environment variables (pure)
      contract.py            topics, scan and status validation (pure)
      contract.schema.json   copy of docs/contract.schema.json
      messages.py            one MQTT message -> scan, status or invalid; row building (pure)
      stats.py               counters and the summary line (pure)
      schema.sql             tables, applied at every start
      db.py                  database layer (psycopg 3)
      app.py                 MQTT loop, writer thread, reconnects, signals
    tests/                   pytest tests; test_db.py has the integration tests
