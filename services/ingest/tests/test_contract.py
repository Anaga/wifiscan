import json

import pytest
from conftest import REPO_ROOT, SAMPLES_DIR

from ingest.contract import SCHEMA_PATH, decode_scan, decode_status, parse_topic, topic_filters

VALID = sorted((SAMPLES_DIR / "valid").glob("*.json"))
INVALID = sorted((SAMPLES_DIR / "invalid").glob("*.json"))


def test_schema_copy_equals_docs():
    docs = REPO_ROOT / "docs" / "contract.schema.json"
    assert json.loads(SCHEMA_PATH.read_text(encoding="utf-8")) == json.loads(
        docs.read_text(encoding="utf-8")
    ), "src/ingest/contract.schema.json differs from docs/contract.schema.json"


def test_samples_exist():
    assert len(VALID) >= 3
    assert len(INVALID) >= 4


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_sample_is_accepted(path):
    payload = decode_scan(path.read_bytes())
    assert payload == json.loads(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_sample_is_rejected_with_a_reason(path):
    with pytest.raises(ValueError) as info:
        decode_scan(path.read_bytes())
    assert str(info.value)


def test_rejection_reasons_are_specific():
    def reason(name):
        with pytest.raises(ValueError) as info:
            decode_scan((SAMPLES_DIR / "invalid" / name).read_bytes())
        return str(info.value)

    assert "invalid JSON" in reason("broken-json.json")
    assert "'seq' is a required property" in reason("missing-field-seq.json")
    assert "WPA4" in reason("unknown-enc.json")
    assert "sorted" in reason("unsorted-networks.json")
    assert "found is smaller" in reason("found-smaller-than-networks.json")


def test_found_larger_than_networks_needs_30_networks():
    payload = json.loads((SAMPLES_DIR / "valid" / "scan-board-esp-3fa2.json").read_text())
    payload["found"] = len(payload["networks"]) + 1
    with pytest.raises(ValueError, match="fewer than 30"):
        decode_scan(json.dumps(payload).encode())


@pytest.mark.parametrize("raw", [b"\xff\xfe", b"", b"[]", b"null", b"42"])
def test_garbage_is_rejected_not_raised_otherwise(raw):
    with pytest.raises(ValueError):
        decode_scan(raw)


def test_topic_filters():
    assert topic_filters("wifiscan") == ["wifiscan/+/scan", "wifiscan/+/status"]


def test_parse_topic():
    assert parse_topic("wifiscan", "wifiscan/esp-3fa2/scan") == ("esp-3fa2", "scan")
    assert parse_topic("lab/wifiscan", "lab/wifiscan/esp-3fa2/status") == ("esp-3fa2", "status")


@pytest.mark.parametrize(
    "topic",
    ["other/esp-3fa2/scan", "wifiscan/esp-3FA2/scan", "wifiscan/esp-3fa2/data",
     "wifiscan/esp-3fa2/scan/x", "wifiscan/scan"],
)
def test_parse_topic_rejects_other_topics(topic):
    with pytest.raises(ValueError):
        parse_topic("wifiscan", topic)


def test_decode_status():
    assert decode_status(b"online") == "online"
    assert decode_status(b"offline") == "offline"
    for raw in (b"ONLINE", b"", b"up", b"\xff"):
        with pytest.raises(ValueError):
            decode_status(raw)
