# api

Read-only HTTP JSON API over the WiFiScan database that `ingest` fills.
FastAPI, served by uvicorn. The `web` page uses it.

- Stateless: any number of copies can run.
- One short database connection per request, no pool: a database that
  was away is used again by the next request after it is back.
- Never writes to the database. The tables are created by `ingest`
  (see [../ingest/README.md](../ingest/README.md)).
- Logs go to stdout (one access line per request).
- SIGTERM or SIGINT (Ctrl+C): stops within 2 s.

## Settings

Environment variables only. Empty means default.

| Variable        | Default                                | Meaning |
|-----------------|----------------------------------------|---------|
| `DATABASE_URL`  | `postgresql://localhost:5432/wifiscan` | `postgresql://user:password@host:5432/database` |
| `HOST`          | `0.0.0.0`                              | address to listen on (all interfaces) |
| `PORT`          | `8000`                                 | port to listen on |
| `APP_VERSION`   | `0.0.0-dev`                            | shown by `/version` |
| `APP_COLOR`     | `blue`                                 | shown by `/version`; a CSS color name (`green`) or hex (`#2e7d32`) |
| `GIT_SHA`       | `unknown`                              | shown by `/version` |
| `NETWORK_TTL_S` | `60`                                   | `/api/networks` shows networks seen in the last this many seconds |
| `STALE_AFTER_S` | `30`                                   | a board without a scan for longer is `stale` |
| `LOG_LEVEL`     | `INFO`                                 | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

The password in `DATABASE_URL` is never logged or returned. An invalid
value stops the program at start with a clear error and exit code 2.
The database user only needs `SELECT` on the tables.

## Endpoints

All answers are JSON with `Cache-Control: no-store`. Times are ISO 8601
in UTC. Everything under `/api` is read-only: other methods than `GET`
answer 405.

### GET /health

`200 {"status": "ok"}` while the process runs. Never touches the
database - use it as a liveness check.

### GET /ready

`200 {"status": "ready"}` if `SELECT 1` on the database works, else
`503 {"status": "not ready", "reason": "database not available: ..."}`.
Use it as a readiness check.

### GET /version

    {"version": "0.0.0-dev", "color": "blue", "git_sha": "unknown"}

From `APP_VERSION`, `APP_COLOR` and `GIT_SHA`. No database access.

### GET /api/boards

One row per board, sorted by id:

    {
      "stale_after_s": 30,
      "boards": [
        {
          "id": "esp-3fa2",
          "board": "fake",
          "fw": "0.1.0",
          "status": "online",
          "seconds_since_last_message": 1.8,
          "networks": 8,
          "last_seq": 42,
          "last_seen": "2026-01-01T12:00:00.123456+00:00"
        }
      ]
    }

- `status`:
  - `offline` - the last status message is `offline` (clean shutdown or
    the board's last will), and no scan arrived after it;
  - `stale` - no scan for more than `STALE_AFTER_S` seconds (or never);
  - `online` - otherwise.
- `seconds_since_last_message`, `last_seen`: the last live message of
  any kind; `null` if none yet.
- `networks`: `found` of the last scan. `last_seq`: `seq` of the last
  scan. Both `null` before the first scan.

### GET /api/networks?board=<id>

One row per BSSID seen in the last `NETWORK_TTL_S` seconds. For every
board the latest value in that time counts.

    {
      "ttl_s": 60,
      "board": null,
      "networks": [
        {
          "ssid": "LabNet-A",
          "hidden": false,
          "bssid": "02:00:00:00:00:01",
          "channel": 6,
          "enc": "WPA2",
          "best_rssi": -48,
          "boards": 2,
          "rssi_by_board": {"esp-3fa2": -48, "esp-9c41": -79},
          "last_seen": "2026-01-01T12:00:00.123456+00:00"
        }
      ]
    }

- Sorted by `best_rssi` (the strongest of the boards' values), strongest
  first, then by `bssid`.
- Hidden networks: `"ssid": "(hidden)"`, `"hidden": true`.
- `ssid`, `channel`, `enc`, `last_seen` come from the latest
  observation.
- `board` (optional): only what this board sees; `boards` is then 1 and
  `rssi_by_board` has only this board. Must be `esp-` + 4 lowercase hex
  characters, otherwise 422.

### Errors

When the database is not available, `/api/...` answers
`503 {"detail": "database not available: ..."}`. Before ingest has
created the tables: `503 {"detail": "tables do not exist yet, ingest
creates them at start (...)"}`.

FastAPI also serves its generated docs at `/docs` and `/openapi.json`.

## Run it locally

You need Python 3.12 and the PostgreSQL database that `ingest` writes
to (see [../ingest/README.md](../ingest/README.md)). From a fresh clone:

    git clone https://github.com/Anaga/wifiscan.git
    cd wifiscan/services/api
    python3.12 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cd src
    DATABASE_URL='postgresql://wifiscan:<the password>@localhost:5432/wifiscan' python -m api

Then:

    curl -s localhost:8000/health
    curl -s localhost:8000/ready
    curl -s localhost:8000/version
    curl -s localhost:8000/api/boards
    curl -s 'localhost:8000/api/networks?board=esp-3fa2'

Another version and color, as a second copy on another port:

    PORT=8001 APP_VERSION=1.1.0 APP_COLOR=green GIT_SHA=abc1234 \
      DATABASE_URL='postgresql://wifiscan:<the password>@localhost:5432/wifiscan' python -m api

## Tests

From `services/api`, in the venv:

    pip install -r requirements-dev.txt
    python -m pytest
    ruff check .

The default tests need no database. Tests that need PostgreSQL are
marked `integration` and are skipped unless `DATABASE_URL` is set. Each
test creates its own temporary schema with the tables from
`services/ingest/src/ingest/schema.sql` (so run them inside a full
clone) and drops it afterwards. The user needs the right to create
schemas in the database (the owner of the database has it):

    DATABASE_URL='postgresql://wifiscan:<the password>@localhost:5432/wifiscan' python -m pytest

## Code layout

    src/api/
      __main__.py   entry point: settings, logging, uvicorn
      config.py     settings from environment variables (pure)
      shaping.py    board status, network rows, sorting, hidden name (pure)
      queries.py    SQL (no FastAPI)
      db.py         database access, one connection per request
      app.py        FastAPI routes
    tests/          pytest tests; test_db.py has the integration tests
