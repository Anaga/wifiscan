"""The message contract (docs/contract.md): topics, scan validation. Pure code, no MQTT.

contract.schema.json is a copy of docs/contract.schema.json; a test keeps the two equal.
"""

import json
import re
from pathlib import Path

from jsonschema import Draft202012Validator

SCHEMA_PATH = Path(__file__).with_name("contract.schema.json")
SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
VALIDATOR = Draft202012Validator(SCHEMA)

BOARD_ID_RE = re.compile(r"^esp-[0-9a-f]{4}$")
MAX_NETWORKS = 30
STATUS_VALUES = ("online", "offline")
MAX_REASON_LEN = 200


def topic_filters(prefix: str) -> list[str]:
    """The topics ingest subscribes to."""
    return [f"{prefix}/+/scan", f"{prefix}/+/status"]


def parse_topic(prefix: str, topic: str) -> tuple[str, str]:
    """Return (board id, 'scan' or 'status'). Raise ValueError for any other topic."""
    head = f"{prefix}/"
    if not topic.startswith(head):
        raise ValueError(f"topic does not start with {head!r}")
    parts = topic[len(head):].split("/")
    if len(parts) != 2 or parts[1] not in ("scan", "status"):
        raise ValueError("topic is not <prefix>/<id>/scan or <prefix>/<id>/status")
    board_id, kind = parts
    if not BOARD_ID_RE.match(board_id):
        raise ValueError(f"board id {board_id!r} in topic is not 'esp-' + 4 lowercase hex chars")
    return board_id, kind


def _short(text: str) -> str:
    return text if len(text) <= MAX_REASON_LEN else text[: MAX_REASON_LEN - 3] + "..."


def scan_errors(payload: object) -> list[str]:
    """Everything wrong with a decoded scan payload; empty list = valid."""
    errors = []
    for error in sorted(VALIDATOR.iter_errors(payload), key=lambda e: list(e.path)):
        where = "/".join(str(p) for p in error.path)
        errors.append(_short(f"{where}: {error.message}" if where else error.message))
    if errors:
        return errors

    networks = payload["networks"]
    rssi = [n["rssi"] for n in networks]
    if rssi != sorted(rssi, reverse=True):
        errors.append("networks are not sorted by rssi, strongest first")
    if payload["found"] < len(networks):
        errors.append("found is smaller than the number of networks")
    if payload["found"] > len(networks) and len(networks) < MAX_NETWORKS:
        errors.append(f"networks has fewer than {MAX_NETWORKS} entries but found is larger")
    return errors


def decode_scan(raw: bytes) -> dict:
    """Decode and validate a scan message. Raise ValueError with the reason if invalid."""
    try:
        payload = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError:
        raise ValueError("payload is not UTF-8") from None
    except ValueError as exc:
        raise ValueError(_short(f"invalid JSON: {exc}")) from None
    errors = scan_errors(payload)
    if errors:
        raise ValueError("; ".join(errors))
    return payload


def decode_status(raw: bytes) -> str:
    """Return 'online' or 'offline'. Raise ValueError for anything else."""
    text = raw.decode("utf-8", errors="replace")
    if text not in STATUS_VALUES:
        raise ValueError(_short(f"status {text!r} is not 'online' or 'offline'"))
    return text
