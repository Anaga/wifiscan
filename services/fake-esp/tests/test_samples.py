import pytest
from contract_check import SAMPLES_DIR, contract_errors

VALID = sorted((SAMPLES_DIR / "valid").glob("*.json"))
INVALID = sorted((SAMPLES_DIR / "invalid").glob("*.json"))


def test_samples_exist():
    assert len(VALID) >= 3
    assert len(INVALID) >= 4


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.name)
def test_valid_sample_matches_contract(path):
    assert contract_errors(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.name)
def test_invalid_sample_is_rejected(path):
    assert contract_errors(path.read_text(encoding="utf-8")) != []


def test_sample_bssids_are_locally_administered():
    import json

    for path in VALID:
        for network in json.loads(path.read_text(encoding="utf-8"))["networks"]:
            assert network["bssid"].startswith("02:")
