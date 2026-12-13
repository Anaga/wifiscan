"""Database layer: a thin wrapper around psycopg. Row building lives in messages.py."""

from pathlib import Path

import psycopg

from ingest.messages import (
    ScanMessage,
    StatusMessage,
    board_row,
    network_rows,
    scan_row,
    status_row,
)

SCHEMA_SQL = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
CONNECT_TIMEOUT_S = 3

UPSERT_BOARD_SCAN = """
INSERT INTO boards (id, board, fw, last_seen, last_scan_at, last_seq, last_found)
VALUES (%(id)s, %(board)s, %(fw)s, %(seen_at)s, %(seen_at)s, %(seq)s, %(found)s)
ON CONFLICT (id) DO UPDATE SET
    board = EXCLUDED.board,
    fw = EXCLUDED.fw,
    last_seen = GREATEST(boards.last_seen, EXCLUDED.last_seen),
    last_scan_at = EXCLUDED.last_scan_at,
    last_seq = EXCLUDED.last_seq,
    last_found = EXCLUDED.last_found
"""

INSERT_SCAN = """
INSERT INTO scans (board_id, received_at, seq, uptime_ms, found, board, fw)
VALUES (%(board_id)s, %(received_at)s, %(seq)s, %(uptime_ms)s, %(found)s, %(board)s, %(fw)s)
RETURNING id
"""

INSERT_NETWORK = """
INSERT INTO scan_networks
    (scan_id, board_id, received_at, bssid, ssid, hidden, rssi, channel, enc)
VALUES
    (%(scan_id)s, %(board_id)s, %(received_at)s, %(bssid)s, %(ssid)s, %(hidden)s,
     %(rssi)s, %(channel)s, %(enc)s)
"""

UPSERT_BOARD_STATUS = """
INSERT INTO boards (id, status, status_at, last_seen)
VALUES (%(id)s, %(status)s, %(status_at)s, %(seen_at)s::timestamptz)
ON CONFLICT (id) DO UPDATE SET
    status = EXCLUDED.status,
    status_at = EXCLUDED.status_at,
    last_seen = GREATEST(boards.last_seen, EXCLUDED.last_seen)
"""


def connect(url: str) -> psycopg.Connection:
    """Open a connection. TCP keepalives make a lost database show up within seconds."""
    return psycopg.connect(
        url,
        connect_timeout=CONNECT_TIMEOUT_S,
        application_name="wifiscan-ingest",
        keepalives=1,
        keepalives_idle=5,
        keepalives_interval=2,
        keepalives_count=2,
    )


def ensure_schema(conn: psycopg.Connection) -> None:
    """Create the tables if they do not exist yet."""
    conn.execute(SCHEMA_SQL)
    conn.commit()


def store_scan(conn: psycopg.Connection, msg: ScanMessage) -> int:
    """Store the board, the scan and its networks in one transaction. Return the scan id."""
    with conn.transaction(), conn.cursor() as cur:
        cur.execute(UPSERT_BOARD_SCAN, board_row(msg))
        cur.execute(INSERT_SCAN, scan_row(msg))
        scan_id = cur.fetchone()[0]
        rows = network_rows(msg, scan_id)
        if rows:
            cur.executemany(INSERT_NETWORK, rows)
    return scan_id


def store_status(conn: psycopg.Connection, msg: StatusMessage) -> None:
    with conn.transaction():
        conn.execute(UPSERT_BOARD_STATUS, status_row(msg))


def store(conn: psycopg.Connection, msg: ScanMessage | StatusMessage) -> None:
    if isinstance(msg, ScanMessage):
        store_scan(conn, msg)
    else:
        store_status(conn, msg)
