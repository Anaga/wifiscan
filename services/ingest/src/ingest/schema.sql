-- WiFiScan database schema. Applied by ingest at every start; safe to run again.
-- Times are when ingest received the message (UTC).

CREATE TABLE IF NOT EXISTS boards (
    id            text PRIMARY KEY,        -- board id, e.g. esp-3fa2
    board         text,                    -- board type from the last scan
    fw            text,                    -- firmware from the last scan
    status        text CHECK (status IN ('online', 'offline')),
    status_at     timestamptz,             -- when the last status message arrived
    last_seen     timestamptz,             -- last live message of any kind
    last_scan_at  timestamptz,
    last_seq      integer,
    last_found    integer                  -- "found" of the last scan
);

CREATE TABLE IF NOT EXISTS scans (
    id           bigserial PRIMARY KEY,
    board_id     text NOT NULL REFERENCES boards (id),
    received_at  timestamptz NOT NULL,
    seq          integer NOT NULL,
    uptime_ms    bigint NOT NULL,
    found        integer NOT NULL,
    board        text NOT NULL,
    fw           text NOT NULL
);

CREATE INDEX IF NOT EXISTS scans_board_received_idx ON scans (board_id, received_at);

-- One row per network in a scan. board_id and received_at are copied from the
-- scan, so "networks seen in the last N seconds" needs no join.
CREATE TABLE IF NOT EXISTS scan_networks (
    scan_id      bigint NOT NULL REFERENCES scans (id) ON DELETE CASCADE,
    board_id     text NOT NULL,
    received_at  timestamptz NOT NULL,
    bssid        text NOT NULL,
    ssid         text NOT NULL,
    hidden       boolean NOT NULL,
    rssi         integer NOT NULL,
    channel      integer NOT NULL,
    enc          text NOT NULL
);

CREATE INDEX IF NOT EXISTS scan_networks_received_idx ON scan_networks (received_at);
CREATE INDEX IF NOT EXISTS scan_networks_scan_idx ON scan_networks (scan_id);
