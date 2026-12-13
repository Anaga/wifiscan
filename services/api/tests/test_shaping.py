from datetime import UTC, datetime, timedelta

import pytest

from api.shaping import HIDDEN_NAME, board_status, shape_boards, shape_networks

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def ago(seconds):
    return NOW - timedelta(seconds=seconds)


def board(**kw):
    row = {
        "id": "esp-3fa2", "board": "fake", "fw": "0.1.0", "status": "online",
        "status_at": ago(100), "last_seen": ago(5), "last_scan_at": ago(5),
        "last_seq": 42, "last_found": 5,
    }
    row.update(kw)
    return row


def seen(bssid, board_id, rssi, at=0, ssid="LabNet-A", hidden=False):
    return {"bssid": bssid, "board_id": board_id, "ssid": ssid, "hidden": hidden,
            "channel": 6, "enc": "WPA2", "rssi": rssi, "received_at": ago(at)}


@pytest.mark.parametrize(
    ("row", "expected"),
    [
        (board(), "online"),
        (board(status=None, status_at=None), "online"),
        (board(last_scan_at=ago(31), last_seen=ago(31)), "stale"),
        (board(last_scan_at=ago(30)), "online"),
        (board(last_scan_at=None, last_seq=None), "stale"),
        (board(status="offline", status_at=ago(2), last_scan_at=ago(12)), "offline"),
        (board(status="offline", status_at=ago(500), last_scan_at=ago(900)), "offline"),
        (board(status="offline", status_at=ago(1), last_scan_at=None), "offline"),
        # Scans after the last will: the board is back even before its "online" arrives.
        (board(status="offline", status_at=ago(20), last_scan_at=ago(3)), "online"),
    ],
)
def test_board_status(row, expected):
    assert board_status(row, NOW, stale_after_s=30) == expected


def test_shape_boards():
    rows = [
        board(id="esp-9c41", last_scan_at=ago(45), last_seen=ago(45)),
        board(),
        board(id="esp-0b7e", status="online", last_seen=None, last_scan_at=None,
              last_seq=None, last_found=None, board=None, fw=None),
    ]
    shaped = shape_boards(rows, NOW, stale_after_s=30)
    assert [b["id"] for b in shaped] == ["esp-0b7e", "esp-3fa2", "esp-9c41"]
    assert shaped[1] == {
        "id": "esp-3fa2", "board": "fake", "fw": "0.1.0", "status": "online",
        "seconds_since_last_message": 5.0, "networks": 5, "last_seq": 42,
        "last_seen": ago(5).isoformat(),
    }
    assert shaped[2]["status"] == "stale"
    assert shaped[0]["status"] == "stale"
    assert shaped[0]["seconds_since_last_message"] is None


def test_two_boards_see_the_same_bssid_best_rssi_is_the_stronger_one():
    rows = [
        seen("02:00:00:00:00:01", "esp-3fa2", -48),
        seen("02:00:00:00:00:01", "esp-9c41", -79),
        seen("02:00:00:00:00:04", "esp-9c41", -51, ssid="Office-Staff"),
        seen("02:00:00:00:00:04", "esp-3fa2", -63, ssid="Office-Staff"),
        seen("02:00:00:00:00:06", "esp-3fa2", -84, ssid="Sensors-Old"),
    ]
    shaped = shape_networks(rows)
    assert [(n["bssid"], n["best_rssi"], n["boards"]) for n in shaped] == [
        ("02:00:00:00:00:01", -48, 2),
        ("02:00:00:00:00:04", -51, 2),
        ("02:00:00:00:00:06", -84, 1),
    ]
    assert shaped[0]["rssi_by_board"] == {"esp-3fa2": -48, "esp-9c41": -79}
    assert list(shaped[1]["rssi_by_board"]) == ["esp-3fa2", "esp-9c41"]


def test_equal_rssi_is_sorted_by_bssid():
    rows = [seen("02:00:00:00:00:09", "esp-3fa2", -60), seen("02:00:00:00:00:02", "esp-3fa2", -60)]
    assert [n["bssid"] for n in shape_networks(rows)] == ["02:00:00:00:00:02", "02:00:00:00:00:09"]


def test_hidden_network_gets_a_display_name():
    shaped = shape_networks([seen("02:00:00:00:00:02", "esp-9c41", -71, ssid="", hidden=True)])
    assert shaped[0]["ssid"] == HIDDEN_NAME == "(hidden)"
    assert shaped[0]["hidden"] is True


def test_name_channel_and_last_seen_come_from_the_latest_observation():
    rows = [
        seen("02:00:00:00:00:01", "esp-3fa2", -50, at=20, ssid="Old-Name"),
        seen("02:00:00:00:00:01", "esp-9c41", -70, at=2, ssid="LabNet-A"),
    ]
    shaped = shape_networks(rows)[0]
    assert shaped["ssid"] == "LabNet-A"
    assert shaped["last_seen"] == ago(2).isoformat()
    assert shaped["best_rssi"] == -50


def test_no_rows_no_networks():
    assert shape_networks([]) == []
