"""Queries against a real PostgreSQL. Run with DATABASE_URL set."""

from datetime import UTC, datetime, timedelta

import pytest
from conftest import DATABASE_URL

from api.app import create_app
from api.config import Config
from api.db import Database, DatabaseUnavailableError

pytestmark = pytest.mark.integration


def insert_scan(conn, board_id, at, seq, networks):
    conn.execute(
        "INSERT INTO boards (id, board, fw, status, status_at, last_seen, last_scan_at,"
        " last_seq, last_found) VALUES (%s, 'fake', '0.1.0', 'online', %s, %s, %s, %s, %s)"
        " ON CONFLICT (id) DO UPDATE SET last_seen = EXCLUDED.last_seen,"
        " last_scan_at = EXCLUDED.last_scan_at, last_seq = EXCLUDED.last_seq,"
        " last_found = EXCLUDED.last_found",
        (board_id, at, at, at, seq, len(networks)),
    )
    scan_id = conn.execute(
        "INSERT INTO scans (board_id, received_at, seq, uptime_ms, found, board, fw)"
        " VALUES (%s, %s, %s, 0, %s, 'fake', '0.1.0') RETURNING id",
        (board_id, at, seq, len(networks)),
    ).fetchone()[0]
    for bssid, ssid, rssi in networks:
        conn.execute(
            "INSERT INTO scan_networks (scan_id, board_id, received_at, bssid, ssid, hidden,"
            " rssi, channel, enc) VALUES (%s, %s, %s, %s, %s, %s, %s, 6, 'WPA2')",
            (scan_id, board_id, at, bssid, ssid, ssid == "", rssi),
        )


def test_ping_boards_and_networks(test_schema):
    conn, schema = test_schema
    now = datetime.now(UTC)
    old = now - timedelta(seconds=300)
    insert_scan(conn, "esp-3fa2", old, 1, [("02:00:00:00:00:09", "Old-Net", -40)])
    insert_scan(conn, "esp-3fa2", now - timedelta(seconds=10), 2,
                [("02:00:00:00:00:01", "LabNet-A", -60), ("02:00:00:00:00:02", "", -71)])
    insert_scan(conn, "esp-3fa2", now - timedelta(seconds=5), 3,
                [("02:00:00:00:00:01", "LabNet-A", -48)])
    insert_scan(conn, "esp-9c41", now - timedelta(seconds=3), 7,
                [("02:00:00:00:00:01", "LabNet-A", -79)])

    db = Database(DATABASE_URL, extra_options=f"-c search_path={schema}")
    db.ping()
    assert [b["id"] for b in db.boards()] == ["esp-3fa2", "esp-9c41"]

    rows = db.network_rows(now - timedelta(seconds=60), None)
    latest = {(r["bssid"], r["board_id"]): r["rssi"] for r in rows}
    assert latest == {
        ("02:00:00:00:00:01", "esp-3fa2"): -48,
        ("02:00:00:00:00:01", "esp-9c41"): -79,
        ("02:00:00:00:00:02", "esp-3fa2"): -71,
    }
    only = db.network_rows(now - timedelta(seconds=60), "esp-9c41")
    assert [(r["bssid"], r["board_id"]) for r in only] == [("02:00:00:00:00:01", "esp-9c41")]

    from fastapi.testclient import TestClient

    client = TestClient(create_app(Config(), db))
    assert client.get("/ready").status_code == 200
    networks = client.get("/api/networks").json()["networks"]
    assert [(n["ssid"], n["best_rssi"], n["boards"]) for n in networks] == [
        ("LabNet-A", -48, 2), ("(hidden)", -71, 1),
    ]
    boards = client.get("/api/boards").json()["boards"]
    assert [(b["id"], b["status"], b["last_seq"]) for b in boards] == [
        ("esp-3fa2", "online", 3), ("esp-9c41", "online", 7),
    ]


def test_missing_tables_give_a_clear_reason(test_schema):
    conn, schema = test_schema
    conn.execute("DROP TABLE scan_networks, scans, boards")
    db = Database(DATABASE_URL, extra_options=f"-c search_path={schema}")
    db.ping()
    with pytest.raises(DatabaseUnavailableError, match="ingest creates them"):
        db.boards()
