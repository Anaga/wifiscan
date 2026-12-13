import json
import random

from contract_check import contract_errors

from fake_esp.scan import (
    ENC_TYPES,
    MAX_NETWORKS,
    REQUIRED_FIELDS,
    UNKNOWN_ENC,
    FakeBoard,
    break_payload,
    build_payload,
    build_pool,
    encode_payload,
    new_board_state,
    scan_networks,
    should_break,
)


def make_board(seed=1, networks=8, bad_msg_rate=0.0, board_id="esp-3fa2"):
    return FakeBoard(
        board_id=board_id,
        board_name="fake",
        fw="0.1.0",
        networks=networks,
        seed=seed,
        bad_msg_rate=bad_msg_rate,
    )


def scans(board, count):
    return [board.next_scan(uptime_ms=1000 * i) for i in range(count)]


def test_payload_matches_contract_schema():
    for seed in range(20):
        for msg in scans(make_board(seed=seed), 30):
            assert contract_errors(msg.text) == [], msg.text


def test_payload_with_many_networks_matches_contract_schema():
    for msg in scans(make_board(networks=40), 30):
        assert contract_errors(msg.text) == [], msg.text


def test_seq_starts_at_zero_and_increases_by_one():
    messages = scans(make_board(), 10)
    assert [json.loads(m.text)["seq"] for m in messages] == list(range(10))
    assert [m.seq for m in messages] == list(range(10))


def test_networks_sorted_strongest_first_and_found_matches():
    for msg in scans(make_board(seed=7, networks=12), 50):
        payload = json.loads(msg.text)
        rssi = [n["rssi"] for n in payload["networks"]]
        assert rssi == sorted(rssi, reverse=True)
        assert payload["found"] == len(payload["networks"]) == msg.found


def test_at_most_30_networks_and_found_counts_all():
    networks = [
        {"ssid": f"Net-{i}", "bssid": f"02:00:00:00:01:{i:02x}", "rssi": -40 - i,
         "channel": 6, "enc": "WPA2"}
        for i in range(45)
    ]
    random.Random(3).shuffle(networks)
    payload = build_payload("esp-3fa2", "fake", "0.1.0", 0, 0, networks)
    assert payload["found"] == 45
    assert len(payload["networks"]) == MAX_NETWORKS
    assert [n["rssi"] for n in payload["networks"]] == [-40 - i for i in range(30)]
    assert contract_errors(encode_payload(payload)) == []


def test_board_with_more_than_30_networks_sends_the_30_strongest():
    payload = json.loads(make_board(networks=40).next_scan(0).text)
    assert payload["found"] == 40
    assert len(payload["networks"]) == MAX_NETWORKS


def test_hidden_network_format():
    pool = build_pool()
    hidden = [ap for ap in pool if ap.hidden]
    assert hidden, "the shared pool should contain hidden networks"

    state = new_board_state(pool, len(pool), random.Random(0))
    networks = scan_networks(state, pool)
    by_bssid = {n["bssid"]: n for n in networks}
    for ap in hidden:
        network = by_bssid[ap.bssid]
        assert network["ssid"] == ""
        assert network["hidden"] is True
    for network in networks:
        if network["ssid"]:
            assert "hidden" not in network


def test_pool_is_shared_fake_and_valid():
    pool = build_pool()
    assert pool == build_pool()
    assert len({ap.bssid for ap in pool}) == len(pool)
    for ap in pool:
        assert ap.bssid.startswith("02:")
        assert ap.enc in ENC_TYPES


def test_different_boards_see_some_of_the_same_bssids_with_own_rssi():
    seen = []
    for i in range(5):
        payload = json.loads(make_board(seed=i, board_id=f"esp-000{i}").next_scan(0).text)
        seen.append({n["bssid"]: n["rssi"] for n in payload["networks"]})
    shared_pairs = [
        (a, b) for a in range(5) for b in range(a + 1, 5) if set(seen[a]) & set(seen[b])
    ]
    assert shared_pairs
    assert any(
        seen[a][bssid] != seen[b][bssid]
        for a, b in shared_pairs
        for bssid in set(seen[a]) & set(seen[b])
    )


def test_rssi_moves_and_networks_come_and_go():
    messages = scans(make_board(seed=5), 100)
    payloads = [json.loads(m.text) for m in messages]
    first = {n["bssid"]: n["rssi"] for n in payloads[0]["networks"]}
    later = {n["bssid"]: n["rssi"] for n in payloads[1]["networks"]}
    assert first != later or payloads[0] != payloads[1]
    bssid_sets = {frozenset(n["bssid"] for n in p["networks"]) for p in payloads}
    assert len(bssid_sets) > 1
    assert all(4 <= p["found"] <= 14 for p in payloads)


def test_bad_msg_rate_zero_never_breaks():
    rng = random.Random(1)
    assert not any(should_break(rng, 0.0) for _ in range(10_000))
    for msg in scans(make_board(bad_msg_rate=0.0), 200):
        assert msg.broken is None
        assert contract_errors(msg.text) == []


def test_bad_msg_rate_one_always_breaks():
    rng = random.Random(1)
    assert all(should_break(rng, 1.0) for _ in range(10_000))
    for msg in scans(make_board(bad_msg_rate=1.0), 200):
        assert msg.broken is not None
        assert contract_errors(msg.text) != [], msg.text


def test_broken_messages_vary_in_kind():
    kinds = {msg.broken.split(" ")[0] for msg in scans(make_board(bad_msg_rate=1.0), 100)}
    assert kinds == {"invalid", "missing", "unknown"}


def test_break_payload_kinds():
    payload = build_payload(
        "esp-3fa2", "fake", "0.1.0", 0, 0,
        [{"ssid": "LabNet-A", "bssid": "02:00:00:00:00:01", "rssi": -50, "channel": 6,
          "enc": "WPA2"}],
    )
    for seed in range(50):
        text, kind = break_payload(payload, random.Random(seed))
        if kind == "invalid JSON":
            try:
                json.loads(text)
            except ValueError:
                pass
            else:
                raise AssertionError("expected invalid JSON")
        elif kind.startswith("missing field"):
            field = kind.split()[-1]
            assert field in REQUIRED_FIELDS
            assert field not in json.loads(text)
        else:
            assert kind == "unknown enc"
            assert json.loads(text)["networks"][0]["enc"] == UNKNOWN_ENC
    assert payload["networks"][0]["enc"] == "WPA2", "original payload must stay unchanged"


def test_break_payload_without_networks_still_breaks():
    payload = build_payload("esp-3fa2", "fake", "0.1.0", 0, 0, [])
    for seed in range(30):
        text, _kind = break_payload(payload, random.Random(seed))
        assert contract_errors(text) != []


def test_bad_msg_rate_does_not_change_the_scans():
    good = [json.loads(m.text) for m in scans(make_board(bad_msg_rate=0.0), 20)]
    mixed = scans(make_board(bad_msg_rate=0.5), 20)
    for expected, msg in zip(good, mixed, strict=True):
        if msg.broken is None:
            assert json.loads(msg.text) == expected


def test_same_seed_gives_same_first_scan():
    assert make_board(seed=42).next_scan(0).text == make_board(seed=42).next_scan(0).text


def test_same_seed_gives_same_sequence():
    a = [m.text for m in scans(make_board(seed=42, bad_msg_rate=0.3), 30)]
    b = [m.text for m in scans(make_board(seed=42, bad_msg_rate=0.3), 30)]
    assert a == b


def test_different_seed_gives_different_first_scan():
    assert make_board(seed=1).next_scan(0).text != make_board(seed=2).next_scan(0).text
