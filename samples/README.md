# samples

Example scan payloads for the message contract in
[../docs/contract.md](../docs/contract.md). Every service tests its
contract handling against these files. File names say what each file
shows.

## valid/

| File | Shows |
|------|-------|
| `scan-board-esp-3fa2.json` | a normal scan of one board |
| `scan-board-esp-9c41-shares-bssids-with-esp-3fa2.json` | a second board that sees some of the same BSSIDs as `esp-3fa2`, with its own signal strengths |
| `scan-with-hidden-network.json` | a hidden network: `"ssid": ""` and `"hidden": true` |
| `scan-no-networks.json` | the first scan after start (`seq` 0) that found nothing |

## invalid/

| File | What is wrong |
|------|---------------|
| `broken-json.json` | not valid JSON (message cut off) |
| `missing-field-seq.json` | required field `seq` is missing |
| `unknown-enc.json` | `enc` value `WPA4` is not in the list |
| `unsorted-networks.json` | `networks` not sorted by `rssi`, strongest first |
| `hidden-network-with-ssid.json` | `"hidden": true` but `ssid` is not empty |
| `empty-ssid-without-hidden-flag.json` | `ssid` is empty but `"hidden": true` is missing |
| `uppercase-bssid.json` | `bssid` has uppercase hex characters |
| `bad-board-id.json` | `id` does not match `esp-` + 4 lowercase hex characters |
| `found-smaller-than-networks.json` | `found` is smaller than the number of listed networks |

The sort order and the `found` rules cannot be expressed in JSON Schema,
so `unsorted-networks.json` and `found-smaller-than-networks.json` pass
`docs/contract.schema.json` and fail only the extra checks in code.
