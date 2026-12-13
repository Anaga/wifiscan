"""SQL for the API. Functions take an open psycopg connection; no FastAPI here."""

from datetime import datetime

import psycopg
from psycopg.rows import dict_row

BOARDS_SQL = """
SELECT id, board, fw, status, status_at, last_seen, last_scan_at, last_seq, last_found
FROM boards
ORDER BY id
"""

# Latest observation of every (bssid, board) pair since a given time.
NETWORKS_SQL = """
SELECT DISTINCT ON (bssid, board_id)
       bssid, board_id, ssid, hidden, channel, enc, rssi, received_at
FROM scan_networks
WHERE received_at >= %(since)s
  AND (%(board)s::text IS NULL OR board_id = %(board)s::text)
ORDER BY bssid, board_id, received_at DESC
"""


def ping(conn: psycopg.Connection) -> None:
    conn.execute("SELECT 1").fetchone()


def fetch_boards(conn: psycopg.Connection) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(BOARDS_SQL).fetchall()


def fetch_network_rows(
    conn: psycopg.Connection, since: datetime, board: str | None
) -> list[dict]:
    with conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(NETWORKS_SQL, {"since": since, "board": board}).fetchall()
