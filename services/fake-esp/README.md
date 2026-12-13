# fake-esp

A program that behaves like a real ESP32 WiFi scanner board: it connects
to an MQTT broker and publishes WiFi scan messages in exactly the format
of [docs/contract.md](../../docs/contract.md). Run several copies to
replace real hardware.

What it does:

- Connects to the broker. If the broker is not reachable or the
  connection is lost, it logs the reason and retries every 5 s. It never
  crashes because of the broker.
- Registers a last will `offline` (retained) on `<prefix>/<id>/status`,
  and publishes `online` (retained) there after connecting.
- Every `INTERVAL_S` seconds publishes one scan to `<prefix>/<id>/scan`
  (QoS 0, not retained).
- Networks come from a pool of fake access points shared by all boards.
  Each board has its own place in the "building", so boards see some of
  the same BSSIDs, each with its own signal strength. Between scans the
  RSSI values drift a little and now and then a network disappears or
  appears. All BSSIDs are locally administered (`02:...`), never real.
- With `BAD_MSG_RATE` > 0, that share of scans is published broken on
  purpose (invalid JSON, a missing field or an unknown `enc`), with a
  warning in the log.
- With `OFFLINE_AFTER_S` > 0, after that many seconds the board "dies":
  it stops publishing and exits (code 0) without a clean MQTT disconnect,
  so the broker publishes the last will `offline`.
- On SIGTERM or SIGINT (Ctrl+C) it publishes `offline` (retained),
  disconnects cleanly and exits with code 0 within 2 s.
- Logs go to stdout, one line per scan:
  `esp-3fa2 | scan #42 | 8 networks | published`.

## Settings

Environment variables only. Empty means default.

| Variable          | Default     | Meaning |
|-------------------|-------------|---------|
| `MQTT_HOST`       | `localhost` | broker host |
| `MQTT_PORT`       | `1883`      | broker port |
| `MQTT_USER`       | (empty)     | empty -> anonymous |
| `MQTT_PASSWORD`   | (empty)     | password for `MQTT_USER` |
| `TOPIC_PREFIX`    | `wifiscan`  | topic prefix, no `#`, `+`, leading or trailing `/` |
| `BOARD_ID`        | (derived)   | `esp-` + 4 lowercase hex chars; see "Board id" |
| `BOARD_NAME`      | `fake`      | value of `"board"` in the payload |
| `INTERVAL_S`      | `10`        | seconds between scans (min 0.1) |
| `NETWORKS`        | `8`         | typical number of networks this board sees (0..40) |
| `BAD_MSG_RATE`    | `0.0`       | 0..1, share of scans sent broken on purpose |
| `OFFLINE_AFTER_S` | `0`         | > 0: after this many seconds the board "dies" (see above) |
| `SEED`            | (from id)   | integer random seed, so a board is reproducible |
| `LOG_LEVEL`       | `INFO`      | `DEBUG`, `INFO`, `WARNING`, `ERROR` |

An invalid value stops the program at start with a clear error and exit
code 2.

### Board id

- If `BOARD_ID` is set, it is used. It must match `esp-` + 4 lowercase
  hex characters, e.g. `esp-3fa2`, otherwise the program exits with an
  error.
- If not, it is derived from the hostname: `esp-` + the first 4 hex
  characters of the SHA-256 of the hostname. Copies on different hosts
  or in different containers get different ids without any
  configuration. Two copies on the same machine have the same hostname,
  so give them different `BOARD_ID` values.
- The id and where it came from are logged at start.

By default the random seed is derived from the board id, so the same
board produces the same scans after a restart. Two boards with the same
`SEED` see the same networks.

## Run it locally

You need Python 3.12 and an MQTT broker. For a local broker, install
Mosquitto (e.g. `brew install mosquitto` or `apt install mosquitto
mosquitto-clients`) and start it in a separate terminal:

    mosquitto -v

From a fresh clone:

    git clone https://github.com/Anaga/wifiscan.git
    cd wifiscan/services/fake-esp
    python3.12 -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cd src
    python -m fake_esp

It publishes a scan every 10 s. Stop it with Ctrl+C.

Faster scans, a second board in another terminal (same machine, so set
`BOARD_ID`):

    INTERVAL_S=2 python -m fake_esp
    INTERVAL_S=2 BOARD_ID=esp-9c41 python -m fake_esp

A board that sends 20% broken messages and dies after 30 s:

    BAD_MSG_RATE=0.2 OFFLINE_AFTER_S=30 python -m fake_esp

### With a broker login

Create a user for a local Mosquitto and start it with a minimal config
(files in a temporary folder, not in the repository):

    mosquitto_passwd -c /tmp/mosquitto-passwd board      # asks for the password
    printf 'listener 1883\nallow_anonymous false\npassword_file /tmp/mosquitto-passwd\n' > /tmp/mosquitto.conf
    mosquitto -c /tmp/mosquitto.conf -v

Then run the board with the same user:

    MQTT_USER=board MQTT_PASSWORD='<the password>' python -m fake_esp

A wrong password is logged as `broker refused the connection: Not
authorized` and retried every 5 s.

## Watch its messages

All boards, with topic names:

    mosquitto_sub -h localhost -t 'wifiscan/#' -v

Only the status of all boards (retained, so you also see boards that
are already offline):

    mosquitto_sub -h localhost -t 'wifiscan/+/status' -v

With a login, add `-u board -P '<the password>'`.

## Tests

From `services/fake-esp`, in the venv:

    pip install -r requirements-dev.txt
    python -m pytest
    ruff check .

The tests need no broker and no network. They read
`docs/contract.schema.json` and `samples/` from the repository root, so
run them inside a full clone.

## Code layout

    src/fake_esp/
      __main__.py   entry point: settings, logging, board id, start
      config.py     settings from environment variables (pure)
      board_id.py   board id validation and derivation (pure)
      scan.py       network pool, scans, payload, broken messages (pure)
      app.py        MQTT layer (paho-mqtt 2.x), reconnects, signals
    tests/          pytest tests, no broker needed
