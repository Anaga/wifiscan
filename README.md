# wifiscan

WiFiScan collects what small WiFi scanner boards see (access points
only) and shows it as one table in the browser. Boards are simulated by
`fake-esp`, which sends exactly the same messages as a real ESP32 board,
so no hardware is needed.

## Architecture

    fake-esp x N --MQTT--> mosquitto --> ingest --SQL--> postgres <--SQL-- api <--HTTP-- web <-- browser

Data goes one way: board -> broker -> ingest -> database -> api -> web
-> browser. Boards publish status and scan messages in the format of the
message contract; ingest validates them and stores the valid ones in
postgres; api serves them as JSON; web shows them. Details:
[docs/architecture.md](docs/architecture.md).

The message contract is the single source of truth for everything that
reads board messages: [docs/contract.md](docs/contract.md), with a JSON
Schema in [docs/contract.schema.json](docs/contract.schema.json).

## Repository layout

    README.md              this file
    LICENSE                MIT
    docs/contract.md       the message contract
    docs/contract.schema.json
                           JSON Schema of the scan payload
    docs/architecture.md   the services and how data flows
    samples/               example messages, valid and invalid
    services/fake-esp/     fake ESP32 scanner board (Python)
    services/ingest/       MQTT -> PostgreSQL (Python)
    services/api/          HTTP JSON API over the database (Python, FastAPI)
    services/web/          the page: static HTML, JS, CSS
    deploy/                DevOps team area - Compose, nginx, deployment

Each Python service is self-contained: its own `requirements.txt`,
`requirements-dev.txt`, `pyproject.toml`, `README.md`, `src/` and
`tests/`. See the service README for settings, how to run it and how to
test it.

## Services

| Service  | What it does | Docs |
|----------|--------------|------|
| fake-esp | behaves like an ESP32 scanner board, publishes scans to MQTT | [services/fake-esp/README.md](services/fake-esp/README.md) |
| ingest   | validates the boards' messages and stores them in PostgreSQL | [services/ingest/README.md](services/ingest/README.md) |
| api      | read-only JSON API over the database, health and version endpoints | [services/api/README.md](services/api/README.md) |
| web      | static page with the Devices and Networks tables | [services/web/README.md](services/web/README.md) |

## License

MIT, see [LICENSE](LICENSE).
