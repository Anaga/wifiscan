# wifiscan

WiFiScan collects WiFi scans (access points only) from ESP32 scanner
boards over MQTT and makes them available through an API and a web page.
Fake boards (fake-esp) replace real hardware, so the whole system runs
without any device.

## Architecture

    scanner boards / fake-esp --MQTT--> broker --> ingest --> DB <-- api <-- web

Boards publish status and scan messages to an MQTT broker in the format
of the message contract. ingest validates and stores them, api serves
them over HTTP, web shows them. Details: [docs/architecture.md](docs/architecture.md).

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
    deploy/                DevOps team area - Compose, nginx, deployment

Each Python service is self-contained: its own `requirements.txt`,
`requirements-dev.txt`, `pyproject.toml`, `README.md`, `src/` and
`tests/`. See the service README for settings, how to run it and how to
test it.

## Services

| Service  | What it does | Docs |
|----------|--------------|------|
| fake-esp | behaves like an ESP32 scanner board, publishes scans to MQTT | [services/fake-esp/README.md](services/fake-esp/README.md) |

## License

MIT, see [LICENSE](LICENSE).
