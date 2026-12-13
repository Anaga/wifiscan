# Architecture

WiFiScan collects WiFi scans from scanner boards and makes them
available through an API and a web page. It only deals with access
points (networks), never with client devices or people.

## Data flow

    +-------------+          +-------------+        +--------+        +-----+        +-----+
    | ESP32 board |  MQTT    |             |  MQTT  |        |        |     |  HTTP  |     |
    | or fake-esp | -------> | MQTT broker | -----> | ingest | -----> | DB  | <----- | api | <---- web
    |  (n copies) |  publish |             |  sub   |        |  write |     |  read  |     |
    +-------------+          +-------------+        +--------+        +-----+        +-----+

1. Scanner boards (real ESP32 boards or fake-esp) publish their status
   and scan results to the MQTT broker. The format is the message
   contract, [contract.md](contract.md).
2. ingest subscribes to all boards, validates every message against the
   contract and stores the valid ones. Invalid messages are logged and
   counted, never stored.
3. api reads the stored data and serves it over HTTP.
4. web shows boards and networks in the browser, using the api.

Only the boards and ingest know about MQTT. Only ingest and api know
about the database.

## Services

| Service    | Folder              | Status |
|------------|---------------------|--------|
| fake-esp   | `services/fake-esp` | done: fake scanner board, see its README |
| ingest     | `services/ingest`   | planned |
| api        | `services/api`      | planned |
| web        | `services/web`      | planned |

## Rules for all services

- Each service is self-contained: its own `requirements.txt` (runtime,
  pinned with `==`), `requirements-dev.txt` (pytest, ruff),
  `pyproject.toml` (ruff configuration), `README.md`, `src/` and
  `tests/`. There is no shared Python package between services.
- Python 3.12.
- Configuration from environment variables only, documented in the
  service README with defaults.
- Logs to stdout via the logging module.
- Logic in pure functions with tests; network and database code is a thin
  layer around them.
- The message contract is [contract.md](contract.md) and
  [contract.schema.json](contract.schema.json). Tests of every service
  check the examples in [../samples](../samples) against it.

## Building, running and deploying

Container images, Compose files, web server configuration and CI
pipelines are not part of the service code. They live in `deploy/` and
the CI configuration, owned by the DevOps team. Each service README lists
what the service needs to run (ports, environment variables, broker).
