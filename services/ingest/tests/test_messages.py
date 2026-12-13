import json
from datetime import UTC, datetime

from conftest import SAMPLES_DIR

from ingest.messages import (
    InvalidMessage,
    ScanMessage,
    StatusMessage,
    board_row,
    network_rows,
    parse_message,
    scan_row,
    status_row,
)

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def sample(name):
    return (SAMPLES_DIR / "valid" / name).read_bytes()


def parse(topic, raw, retained=False):
    return parse_message("wifiscan", topic, raw, retained, NOW)


def test_valid_scan():
    msg = parse("wifiscan/esp-3fa2/scan", sample("scan-board-esp-3fa2.json"))
    assert isinstance(msg, ScanMessage)
    assert msg.board_id == "esp-3fa2"
    assert msg.payload["seq"] == 42
    assert msg.describe() == "esp-3fa2 | scan #42 | 5 networks"


def test_scan_with_id_of_another_board_is_invalid():
    msg = parse("wifiscan/esp-0000/scan", sample("scan-board-esp-3fa2.json"))
    assert isinstance(msg, InvalidMessage)
    assert "does not match the topic" in msg.reason
    assert msg.topic == "wifiscan/esp-0000/scan"


def test_invalid_samples_become_invalid_messages():
    for path in sorted((SAMPLES_DIR / "invalid").glob("*.json")):
        msg = parse("wifiscan/esp-3fa2/scan", path.read_bytes())
        assert isinstance(msg, InvalidMessage), path.name
        assert msg.reason


def test_status_messages():
    live = parse("wifiscan/esp-3fa2/status", b"online")
    assert live == StatusMessage("esp-3fa2", "online", NOW, retained=False)
    old = parse("wifiscan/esp-3fa2/status", b"offline", retained=True)
    assert old.status == "offline" and old.retained
    assert old.describe() == "esp-3fa2 | status offline (retained)"


def test_bad_status_and_bad_topic_are_invalid():
    assert isinstance(parse("wifiscan/esp-3fa2/status", b"maybe"), InvalidMessage)
    assert isinstance(parse("wifiscan/not-a-board/scan", b"{}"), InvalidMessage)


def test_rows_for_a_scan_with_a_hidden_network():
    raw = sample("scan-with-hidden-network.json")
    msg = parse("wifiscan/esp-9c41/scan", raw)
    payload = json.loads(raw)

    assert board_row(msg) == {
        "id": "esp-9c41", "board": "fake", "fw": "0.1.0", "seen_at": NOW, "seq": 18, "found": 3,
    }
    assert scan_row(msg)["uptime_ms"] == payload["uptime_ms"]
    rows = network_rows(msg, scan_id=7)
    assert [r["bssid"] for r in rows] == [n["bssid"] for n in payload["networks"]]
    assert all(r["scan_id"] == 7 and r["received_at"] == NOW for r in rows)
    hidden = [r for r in rows if r["hidden"]]
    assert len(hidden) == 1 and hidden[0]["ssid"] == ""


def test_scan_without_networks_has_no_network_rows():
    msg = parse("wifiscan/esp-0b7e/scan", sample("scan-no-networks.json"))
    assert isinstance(msg, ScanMessage)
    assert network_rows(msg, 1) == []


def test_retained_status_does_not_count_as_seen():
    live = StatusMessage("esp-3fa2", "online", NOW, retained=False)
    old = StatusMessage("esp-3fa2", "offline", NOW, retained=True)
    assert status_row(live)["seen_at"] == NOW
    assert status_row(old)["seen_at"] is None
    assert status_row(old)["status"] == "offline"
