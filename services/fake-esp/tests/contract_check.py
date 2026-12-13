"""Contract checks for tests: JSON Schema plus the rules the schema cannot express."""

import json
from pathlib import Path

from jsonschema import Draft202012Validator

REPO_ROOT = Path(__file__).resolve().parents[3]
SCHEMA_PATH = REPO_ROOT / "docs" / "contract.schema.json"
SAMPLES_DIR = REPO_ROOT / "samples"

SCHEMA = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
Draft202012Validator.check_schema(SCHEMA)
VALIDATOR = Draft202012Validator(SCHEMA)


def contract_errors(text: str) -> list[str]:
    """Everything wrong with a scan message text; empty list = valid."""
    try:
        payload = json.loads(text)
    except ValueError as exc:
        return [f"invalid JSON: {exc}"]

    errors = [error.message for error in VALIDATOR.iter_errors(payload)]
    if errors:
        return errors

    networks = payload["networks"]
    rssi = [n["rssi"] for n in networks]
    if rssi != sorted(rssi, reverse=True):
        errors.append("networks are not sorted by rssi, strongest first")
    if payload["found"] < len(networks):
        errors.append("found is smaller than the number of networks")
    if payload["found"] > len(networks) and len(networks) < 30:
        errors.append("networks has fewer than 30 entries but found is larger")
    return errors
