from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from api.app import create_app
from api.config import Config
from api.db import Database, DatabaseUnavailableError

NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


class FakeStore:
    def __init__(self, boards=(), network_rows=()):
        self._boards = list(boards)
        self._network_rows = list(network_rows)
        self.calls = []

    def ping(self):
        self.calls.append("ping")

    def boards(self):
        self.calls.append("boards")
        return self._boards

    def network_rows(self, since, board):
        self.calls.append(("network_rows", since, board))
        return [r for r in self._network_rows if board is None or r["board_id"] == board]


class NoDatabase:
    """Every database access fails, like a database that is down."""

    def __init__(self):
        self.calls = 0

    def _fail(self, *_args):
        self.calls += 1
        raise DatabaseUnavailableError("database not available: connection refused")

    ping = boards = network_rows = _fail


def client(store, config=None):
    return TestClient(create_app(config or Config(), store, clock=lambda: NOW))


def row(bssid, board_id, rssi):
    return {"bssid": bssid, "board_id": board_id, "ssid": "LabNet-A", "hidden": False,
            "channel": 6, "enc": "WPA2", "rssi": rssi, "received_at": NOW}


def test_health_never_touches_the_database():
    store = NoDatabase()
    response = client(store).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert store.calls == 0


def test_ready_without_database_is_503_with_the_reason():
    response = client(NoDatabase()).get("/ready")
    assert response.status_code == 503
    assert "connection refused" in response.json()["reason"]


def test_ready_with_a_real_unreachable_database_is_503():
    store = Database("postgresql://nobody@127.0.0.1:1/wifiscan", connect_timeout=1)
    response = client(store).get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not ready"
    assert response.json()["reason"].startswith("database not available")


def test_ready_with_database():
    assert client(FakeStore()).get("/ready").json() == {"status": "ready"}


def test_version_comes_from_the_config():
    config = Config(app_version="1.2.3", app_color="green", git_sha="abc1234")
    assert client(FakeStore(), config).get("/version").json() == {
        "version": "1.2.3", "color": "green", "git_sha": "abc1234",
    }


def test_version_defaults():
    assert client(FakeStore()).get("/version").json() == {
        "version": "0.0.0-dev", "color": "blue", "git_sha": "unknown",
    }


def test_boards():
    store = FakeStore(boards=[{
        "id": "esp-3fa2", "board": "fake", "fw": "0.1.0", "status": "online",
        "status_at": NOW - timedelta(seconds=99), "last_seen": NOW - timedelta(seconds=40),
        "last_scan_at": NOW - timedelta(seconds=40), "last_seq": 7, "last_found": 3,
    }])
    body = client(store).get("/api/boards").json()
    assert body["stale_after_s"] == 30
    assert body["boards"][0]["status"] == "stale"
    assert body["boards"][0]["seconds_since_last_message"] == 40.0


def test_networks_uses_the_ttl_and_sorts_strongest_first():
    store = FakeStore(network_rows=[
        row("02:00:00:00:00:05", "esp-3fa2", -70),
        row("02:00:00:00:00:01", "esp-3fa2", -48),
        row("02:00:00:00:00:01", "esp-9c41", -79),
    ])
    body = client(store, Config(network_ttl_s=90)).get("/api/networks").json()
    assert body["ttl_s"] == 90
    assert [(n["bssid"], n["best_rssi"], n["boards"]) for n in body["networks"]] == [
        ("02:00:00:00:00:01", -48, 2), ("02:00:00:00:00:05", -70, 1),
    ]
    assert store.calls == [("network_rows", NOW - timedelta(seconds=90), None)]


def test_networks_filtered_by_board():
    store = FakeStore(network_rows=[
        row("02:00:00:00:00:01", "esp-3fa2", -48),
        row("02:00:00:00:00:01", "esp-9c41", -79),
        row("02:00:00:00:00:04", "esp-9c41", -51),
    ])
    body = client(store).get("/api/networks", params={"board": "esp-9c41"}).json()
    assert body["board"] == "esp-9c41"
    assert [n["bssid"] for n in body["networks"]] == ["02:00:00:00:00:04", "02:00:00:00:00:01"]
    assert body["networks"][1]["rssi_by_board"] == {"esp-9c41": -79}


def test_networks_rejects_a_bad_board_id():
    response = client(FakeStore()).get("/api/networks", params={"board": "x' or 1=1"})
    assert response.status_code == 422


@pytest.mark.parametrize("path", ["/api/boards", "/api/networks"])
def test_api_without_database_is_503(path):
    response = client(NoDatabase()).get(path)
    assert response.status_code == 503
    assert "connection refused" in response.json()["detail"]


@pytest.mark.parametrize("path", ["/api/boards", "/api/networks"])
@pytest.mark.parametrize("method", ["post", "put", "patch", "delete"])
def test_api_is_read_only(path, method):
    assert getattr(client(FakeStore()), method)(path).status_code == 405


def test_responses_are_not_cached():
    assert client(FakeStore()).get("/api/boards").headers["cache-control"] == "no-store"
