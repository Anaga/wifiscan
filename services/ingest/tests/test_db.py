"""Database tests. Integration tests need PostgreSQL: set DATABASE_URL."""

import queue
import threading
import time
from datetime import UTC, datetime, timedelta

import pytest
from conftest import SAMPLES_DIR

from ingest import db
from ingest.app import Writer
from ingest.config import Config
from ingest.messages import InvalidMessage, StatusMessage, parse_message
from ingest.stats import Stats

T0 = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def scan(name, board_id, at=T0):
    raw = (SAMPLES_DIR / "valid" / name).read_bytes()
    return parse_message("wifiscan", f"wifiscan/{board_id}/scan", raw, False, at)


def test_writer_without_database_keeps_retrying_and_stops_on_request():
    stop = threading.Event()
    stats = Stats()
    config = Config(database_url="postgresql://nobody@127.0.0.1:1/wifiscan")
    writer = Writer(config, queue.Queue(), stats, stop)
    writer.start()
    deadline = time.monotonic() + 5
    while stats.snapshot().last_error is None and time.monotonic() < deadline:
        time.sleep(0.05)
    assert stats.snapshot().last_error.startswith("database:")
    stop.set()
    writer.join(timeout=2)
    assert not writer.is_alive()


@pytest.mark.integration
def test_schema_can_be_applied_twice(conn):
    db.ensure_schema(conn)
    db.ensure_schema(conn)
    tables = {row[0] for row in conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()"
    )}
    assert {"boards", "scans", "scan_networks"} <= tables


@pytest.mark.integration
def test_store_scans_of_two_boards(conn):
    db.ensure_schema(conn)
    db.store(conn, scan("scan-board-esp-3fa2.json", "esp-3fa2"))
    db.store(conn, scan("scan-board-esp-9c41-shares-bssids-with-esp-3fa2.json", "esp-9c41"))
    later = T0 + timedelta(seconds=10)
    db.store(conn, scan("scan-with-hidden-network.json", "esp-9c41", later))

    boards = conn.execute(
        "SELECT id, board, fw, last_seq, last_found, last_scan_at, last_seen"
        " FROM boards ORDER BY id"
    ).fetchall()
    assert boards == [
        ("esp-3fa2", "fake", "0.1.0", 42, 5, T0, T0),
        ("esp-9c41", "fake", "0.1.0", 18, 3, later, later),
    ]
    assert conn.execute("SELECT count(*) FROM scans").fetchone()[0] == 3
    assert conn.execute("SELECT count(*) FROM scan_networks").fetchone()[0] == 5 + 4 + 3
    shared = conn.execute(
        "SELECT board_id, rssi FROM scan_networks WHERE bssid = '02:00:00:00:00:01'"
        " ORDER BY board_id, received_at"
    ).fetchall()
    assert shared == [("esp-3fa2", -48), ("esp-9c41", -79), ("esp-9c41", -78)]
    hidden = conn.execute(
        "SELECT ssid, hidden FROM scan_networks WHERE bssid = '02:00:00:00:00:02'"
    ).fetchall()
    assert hidden == [("", True)]


@pytest.mark.integration
def test_scan_without_networks_is_stored(conn):
    db.ensure_schema(conn)
    db.store(conn, scan("scan-no-networks.json", "esp-0b7e"))
    assert conn.execute("SELECT count(*) FROM scans").fetchone()[0] == 1
    assert conn.execute("SELECT count(*) FROM scan_networks").fetchone()[0] == 0


@pytest.mark.integration
def test_invalid_samples_are_never_stored(conn):
    db.ensure_schema(conn)
    for path in sorted((SAMPLES_DIR / "invalid").glob("*.json")):
        msg = parse_message("wifiscan", "wifiscan/esp-3fa2/scan", path.read_bytes(), False, T0)
        assert isinstance(msg, InvalidMessage), path.name
    assert conn.execute("SELECT count(*) FROM boards").fetchone()[0] == 0


@pytest.mark.integration
def test_status_updates(conn):
    db.ensure_schema(conn)
    db.store(conn, StatusMessage("esp-3fa2", "offline", T0, retained=True))
    row = conn.execute("SELECT status, status_at, last_seen FROM boards").fetchone()
    assert row == ("offline", T0, None)

    later = T0 + timedelta(seconds=5)
    db.store(conn, StatusMessage("esp-3fa2", "online", later, retained=False))
    db.store(conn, scan("scan-board-esp-3fa2.json", "esp-3fa2", T0 + timedelta(seconds=6)))
    row = conn.execute("SELECT status, status_at, last_seen, board FROM boards").fetchone()
    assert row == ("online", later, T0 + timedelta(seconds=6), "fake")
