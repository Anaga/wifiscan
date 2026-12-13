"""Turn one MQTT message into something to store, or a reason to reject it. Pure code."""

from dataclasses import dataclass
from datetime import datetime

from ingest.contract import decode_scan, decode_status, parse_topic


@dataclass(frozen=True)
class ScanMessage:
    board_id: str
    payload: dict
    received_at: datetime

    def describe(self) -> str:
        return f"{self.board_id} | scan #{self.payload['seq']} | {self.payload['found']} networks"


@dataclass(frozen=True)
class StatusMessage:
    board_id: str
    status: str
    received_at: datetime
    retained: bool  # delivered from the broker's store when ingest subscribed, not live

    def describe(self) -> str:
        retained = " (retained)" if self.retained else ""
        return f"{self.board_id} | status {self.status}{retained}"


@dataclass(frozen=True)
class InvalidMessage:
    topic: str
    reason: str


Message = ScanMessage | StatusMessage | InvalidMessage


def parse_message(
    prefix: str, topic: str, raw: bytes, retained: bool, received_at: datetime
) -> Message:
    """Classify a message. Never raises: anything wrong becomes an InvalidMessage."""
    try:
        board_id, kind = parse_topic(prefix, topic)
        if kind == "status":
            return StatusMessage(board_id, decode_status(raw), received_at, retained)
        payload = decode_scan(raw)
    except ValueError as exc:
        return InvalidMessage(topic, str(exc))
    if payload["id"] != board_id:
        return InvalidMessage(
            topic, f"id {payload['id']!r} in the payload does not match the topic"
        )
    return ScanMessage(board_id, payload, received_at)


def board_row(msg: ScanMessage) -> dict:
    """Parameters for the board upsert after a scan."""
    p = msg.payload
    return {
        "id": msg.board_id,
        "board": p["board"],
        "fw": p["fw"],
        "seen_at": msg.received_at,
        "seq": p["seq"],
        "found": p["found"],
    }


def scan_row(msg: ScanMessage) -> dict:
    p = msg.payload
    return {
        "board_id": msg.board_id,
        "received_at": msg.received_at,
        "seq": p["seq"],
        "uptime_ms": p["uptime_ms"],
        "found": p["found"],
        "board": p["board"],
        "fw": p["fw"],
    }


def network_rows(msg: ScanMessage, scan_id: int) -> list[dict]:
    return [
        {
            "scan_id": scan_id,
            "board_id": msg.board_id,
            "received_at": msg.received_at,
            "bssid": n["bssid"],
            "ssid": n["ssid"],
            "hidden": n.get("hidden", False),
            "rssi": n["rssi"],
            "channel": n["channel"],
            "enc": n["enc"],
        }
        for n in msg.payload["networks"]
    ]


def status_row(msg: StatusMessage) -> dict:
    """Parameters for the status upsert. A retained message is old news: no last_seen."""
    return {
        "id": msg.board_id,
        "status": msg.status,
        "status_at": msg.received_at,
        "seen_at": None if msg.retained else msg.received_at,
    }
