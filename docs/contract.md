# Message contract

This is the single source of truth for the messages that scanner boards
publish to the MQTT broker. Real ESP32 boards and fake boards (fake-esp)
publish exactly this format, and every consumer relies on it.

The machine-readable JSON Schema of the scan payload is
[contract.schema.json](contract.schema.json). Example messages, valid and
invalid, are in [../samples](../samples).

## Topics

`<prefix>` is configurable, default `wifiscan`. `<id>` is the board id.

| Topic                  | Retained | Payload                            |
|------------------------|----------|------------------------------------|
| `<prefix>/<id>/status` | yes      | `online` or `offline` (plain text) |
| `<prefix>/<id>/scan`   | no       | JSON, see below                    |

The status topic is also the board's MQTT last will: if a board drops off
without a clean disconnect, the broker publishes `offline` (retained) for
it. A board publishes `online` (retained) right after connecting and
`offline` (retained) before a clean shutdown.

To follow all boards: subscribe to `<prefix>/#`.

## Board id

`esp-` + 4 lowercase hex characters, e.g. `esp-3fa2`.
Regular expression: `^esp-[0-9a-f]{4}$`.

## Scan payload

    {
      "id": "esp-3fa2",
      "board": "fake",
      "fw": "0.1.0",
      "uptime_ms": 123456,
      "seq": 42,
      "found": 2,
      "networks": [
        {"ssid": "LabNet-A", "bssid": "02:00:00:00:00:01", "rssi": -48, "channel": 6,  "enc": "WPA2"},
        {"ssid": "",         "bssid": "02:00:00:00:00:02", "rssi": -71, "channel": 11, "enc": "WPA2", "hidden": true}
      ]
    }

| Field       | Type    | Meaning |
|-------------|---------|---------|
| `id`        | string  | board id, see above |
| `board`     | string  | board type or name, e.g. `fake` or `esp32-devkit` |
| `fw`        | string  | firmware version |
| `uptime_ms` | integer | milliseconds since the board started |
| `seq`       | integer | scan sequence number, see rules |
| `found`     | integer | number of networks the scan returned |
| `networks`  | array   | the networks, see rules |

Each network:

| Field     | Type    | Meaning |
|-----------|---------|---------|
| `ssid`    | string  | network name, `""` for a hidden network |
| `bssid`   | string  | access point MAC address |
| `rssi`    | integer | signal strength in dBm (negative, higher is stronger) |
| `channel` | integer | WiFi channel |
| `enc`     | string  | encryption, see rules |
| `hidden`  | boolean | only present (and `true`) for hidden networks |

## Rules

- `seq` starts at 0 after start and increases by 1 per published scan.
  A gap in `seq` means a scan was lost; a drop back to 0 means the board
  restarted.
- `found` = number of networks the scan returned; `networks` = at most
  the 30 strongest, sorted by `rssi`, strongest first. So `found` can be
  larger than the length of `networks`, but only when `networks` has
  exactly 30 entries.
- `enc` is one of: `OPEN`, `WEP`, `WPA`, `WPA2`, `WPA2-ENT`, `WPA3`,
  `WPA2/WPA3`, `OTHER`.
- Hidden networks: `ssid` is `""` and `"hidden": true`.
- `bssid`: 6 lowercase hex pairs separated by `:`.
- No other fields are allowed, neither at the top level nor in a network.
- Real ESP32 boards publish exactly this format; fake boards must too.

The JSON Schema covers everything except the sort order and the
`found` / 30 relation, which consumers check in code.
