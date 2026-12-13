# WiFiScan - architecture
 
WiFiScan collects what small WiFi scanner boards see and shows it as
one table in the browser. Boards in different rooms report the WiFi
access points around them; the system stores the reports and answers
"which networks exist, where, and how strong".
 
In this repository the boards are simulated: `fake-esp` sends exactly
the same messages as a real ESP32 board, so no hardware is needed.
 
## Overview
 
```
 fake-esp x N                                          browser
     |                                                    ^
     | MQTT publish                                       | HTTP
     v                                                    |
 +----------+   MQTT subscribe   +--------+   SQL    +---------+
 | mosquitto| -----------------> | ingest | -------> |postgres |
 | (broker) |                    +--------+          +---------+
 +----------+                                             ^
                                                          | SQL (read)
                                    +-----+   HTTP   +---------+
                       browser <--- | web | <------- |   api   |
                                    +-----+  /api/*  +---------+
```
 
Data goes one way: board -> broker -> ingest -> database -> api -> web
-> browser. Nothing flows back to the boards.
 
## Components
 
| Component | What it does | Code | Talks to | Default port |
|-----------|--------------|------|----------|--------------|
| fake-esp  | Pretends to be a scanner board: publishes its status and a scan every few seconds | `services/fake-esp` | broker (MQTT, client) | - |
| mosquitto | MQTT broker: receives messages and passes them to subscribers | none (ready-made image) | - | 1883 |
| ingest    | Subscribes to all boards, validates every message, stores valid ones | `services/ingest` | broker (MQTT, client), postgres (SQL) | - |
| postgres  | Stores boards, scans and the networks seen in each scan | none (ready-made image) | - | 5432 |
| api       | Read-only HTTP JSON API over the database; health and version endpoints | `services/api` | postgres (SQL) | 8000 |
| web       | Static page (HTML, JS, CSS) that shows the tables | `services/web` | api (HTTP, from the browser) | decided by DevOps |
 
`fake-esp`, `ingest` and `api` are Python 3.12 programs. `web` is plain
static files, no build step. `mosquitto` and `postgres` are not written
here - they are standard images or packages.
 
## One message, end to end
 
1. A board scans the air and publishes JSON to `wifiscan/<id>/scan`.
   When it connects it publishes `online` (retained) to
   `wifiscan/<id>/status`; if it disappears, the broker publishes its
   last will `offline`.
2. The broker passes the message to every subscriber. It does not store
   normal messages - a scan nobody is subscribed to is lost.
3. `ingest` is subscribed to `wifiscan/+/scan` and `wifiscan/+/status`.
   It checks the message against the contract. Invalid messages are
   logged and counted, never stored.
4. Valid scans go into `postgres`: the board, the scan, and one row per
   network seen in it.
5. The browser loads `web`. Every few seconds the page asks the `api`
   for `/api/boards` and `/api/networks`.
6. `api` reads the database and answers with JSON: one row per board,
   one row per network (strongest first).
 
## The message contract
 
The format of the MQTT messages is the most important interface in the
project. It is defined once in `docs/contract.md` and as JSON Schema in
`docs/contract.schema.json`. Real boards and `fake-esp` publish exactly
this format; `ingest` rejects everything else. Changing the contract
means changing every service - it only changes through an issue.
 
## HTTP API (summary)
 
| Endpoint            | Answer |
|---------------------|--------|
| `GET /health`       | 200 while the process runs - no database access |
| `GET /ready`        | 200 only if the database answers, else 503 |
| `GET /version`      | version, color and git sha of the running api |
| `GET /api/boards`   | one row per board: status, last seen, last scan |
| `GET /api/networks` | one row per network seen recently, strongest first; `?board=<id>` filters |
 
The details are in `services/api/README.md`.
 
## Configuration
 
Every service is configured with environment variables only. Nothing
is hard-coded: no hosts, IPs, passwords or topic prefixes. The defaults
(`localhost`, standard ports, prefix `wifiscan`) are for running a
service alone on a laptop. Each service README has the full list.
 
The connections that must be configured when the services run together:
 
| Service  | Needs to know |
|----------|---------------|
| fake-esp | where the broker is, login if any |
| ingest   | where the broker is, login if any; where the database is (`DATABASE_URL`) |
| api      | where the database is (`DATABASE_URL`) |
| web      | nothing - it calls `/api/...` and `/version` on the same address it was loaded from |
 
## Running more than one copy
 
- `fake-esp`: any number of copies. A board id is derived from the
  host name unless `BOARD_ID` is set, so copies in different containers
  get different ids without extra configuration.
- `api`: stateless, any number of copies.
- `ingest`: one copy. (Why? A good question for the DevOps team.)
- `postgres`, `mosquitto`: one each.
 
## Who owns what
 
| Area | Owner |
|------|-------|
| Application code, its tests and docs (`services/*`, `docs/`, `samples/`) | dev team |
| Everything that builds, packages, runs and checks the code: Dockerfiles, Compose, web server config, CI pipelines (`deploy/`, CI files) | DevOps team |
 
The dev team never adds packaging or CI files. If the code needs
something to run (a port, a variable, a route), the pull request says
so under "Needs from DevOps".
 
## Open for the DevOps team
 
These are not decided in the code on purpose:
 
- How the services are packaged and started together.
- Which ports are visible from outside, and which stay internal.
- What serves the `web` files, and what routes `/api/...` and
  `/version` from the browser to the `api`.
- Which broker the system uses: the shared course broker, or one of its
  own.
- Where the database keeps its data, and what happens to it on restart.
- How every change is built and tested automatically.
 
