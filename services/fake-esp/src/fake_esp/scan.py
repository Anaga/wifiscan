"""Scan generation and payload building. Pure code, no MQTT.

All boards draw their networks from one shared pool of access points
placed along a building. A board has its own position in the building
(from its seed), sees the access points closest to it, with signal
strength falling off with distance. So boards near each other see some of
the same BSSIDs, each with its own RSSI. Between scans RSSI values drift a
little, and now and then a network disappears or a nearby one appears.
"""

import json
import random
from dataclasses import dataclass, field

ENC_TYPES = ("OPEN", "WEP", "WPA", "WPA2", "WPA2-ENT", "WPA3", "WPA2/WPA3", "OTHER")
MAX_NETWORKS = 30
REQUIRED_FIELDS = ("id", "board", "fw", "uptime_ms", "seq", "found", "networks")

POOL_SIZE = 40
POOL_SEED = "wifiscan-shared-pool-v1"
BUILDING_LENGTH_M = 100.0
SSID_NAMES = (
    "LabNet-A", "LabNet-B", "Office-Staff", "Office-IoT", "Guest-Open",
    "Meeting-1", "Meeting-2", "Meeting-3", "Printer-Hall", "Sensors-Old",
    "Storage-AP", "Cafe-Free",
)
CHANNELS = (1, 6, 11, 1, 6, 11, 36, 40, 44, 48, 149, 153)
ENC_WEIGHTS = (6, 1, 2, 40, 10, 8, 12, 2)
HIDDEN_SHARE = 0.1

RSSI_MIN = -95
RSSI_MAX = -30
RSSI_DRIFT_DB = 3
RSSI_SWING_DB = 8
CHANGE_CHANCE = 0.1

BREAK_KINDS = ("invalid JSON", "missing field", "unknown enc")
UNKNOWN_ENC = "WPA4"


@dataclass(frozen=True)
class AccessPoint:
    ssid: str
    bssid: str
    channel: int
    enc: str
    position_m: float

    @property
    def hidden(self) -> bool:
        return self.ssid == ""


@dataclass
class BoardState:
    """What one board can see: candidates with base RSSI, and what is visible now."""

    target: int
    base_rssi: dict[str, int]
    visible: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class ScanMessage:
    seq: int
    found: int
    text: str
    broken: str | None  # kind of breakage, None for a valid message


def fake_bssid(index: int) -> str:
    """Locally administered BSSID (first byte 02), never a real vendor address."""
    return f"02:00:00:00:{(index >> 8) & 0xFF:02x}:{index & 0xFF:02x}"


def build_pool(size: int = POOL_SIZE) -> list[AccessPoint]:
    """The access points of the building. Identical for every board."""
    rng = random.Random(POOL_SEED)
    pool = []
    for i in range(size):
        hidden = rng.random() < HIDDEN_SHARE
        pool.append(
            AccessPoint(
                ssid="" if hidden else rng.choice(SSID_NAMES),
                bssid=fake_bssid(i + 1),
                channel=rng.choice(CHANNELS),
                enc=rng.choices(ENC_TYPES, weights=ENC_WEIGHTS)[0],
                position_m=rng.uniform(0.0, BUILDING_LENGTH_M),
            )
        )
    return pool


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, value))


def rssi_at_distance(distance_m: float, rng: random.Random) -> int:
    """Rough indoor signal strength in dBm at a distance, with some noise."""
    return _clamp(round(-35 - 0.9 * distance_m + rng.uniform(-4, 4)), RSSI_MIN, RSSI_MAX)


def new_board_state(pool: list[AccessPoint], networks: int, rng: random.Random) -> BoardState:
    """Place a board in the building and pick what it sees at the first scan."""
    position = rng.uniform(0.0, BUILDING_LENGTH_M)
    nearest = sorted(pool, key=lambda ap: abs(ap.position_m - position))
    candidates = nearest[: min(len(pool), networks + networks // 2 + 2)]
    base = {ap.bssid: rssi_at_distance(abs(ap.position_m - position), rng) for ap in candidates}
    visible = {bssid: base[bssid] for bssid in list(base)[:networks]}
    return BoardState(target=networks, base_rssi=base, visible=visible)


def step(state: BoardState, rng: random.Random) -> None:
    """Move the board's view on by one scan: RSSI drift, networks come and go."""
    for bssid in state.visible:
        base = state.base_rssi[bssid]
        moved = state.visible[bssid] + rng.randint(-RSSI_DRIFT_DB, RSSI_DRIFT_DB)
        moved = _clamp(moved, base - RSSI_SWING_DB, base + RSSI_SWING_DB)
        state.visible[bssid] = _clamp(moved, RSSI_MIN, RSSI_MAX)

    # Pull the count back towards the target, so it varies but does not wander off.
    count = len(state.visible)
    drop_chance = CHANGE_CHANCE * (2 if count > state.target else 1)
    add_chance = CHANGE_CHANCE * (2 if count < state.target else 1)

    if state.visible and rng.random() < drop_chance:
        del state.visible[rng.choice(sorted(state.visible))]
    away = sorted(set(state.base_rssi) - set(state.visible))
    if away and rng.random() < add_chance:
        bssid = rng.choice(away)
        state.visible[bssid] = state.base_rssi[bssid]


def scan_networks(state: BoardState, pool: list[AccessPoint]) -> list[dict]:
    """The networks a scan returns now, in contract format, unsorted."""
    by_bssid = {ap.bssid: ap for ap in pool}
    networks = []
    for bssid, rssi in state.visible.items():
        ap = by_bssid[bssid]
        network = {
            "ssid": ap.ssid,
            "bssid": ap.bssid,
            "rssi": rssi,
            "channel": ap.channel,
            "enc": ap.enc,
        }
        if ap.hidden:
            network["hidden"] = True
        networks.append(network)
    return networks


def build_payload(
    board_id: str,
    board_name: str,
    fw: str,
    uptime_ms: int,
    seq: int,
    networks: list[dict],
) -> dict:
    """Scan payload: found = all networks, list = the 30 strongest, strongest first."""
    ordered = sorted(networks, key=lambda n: (-n["rssi"], n["bssid"]))
    return {
        "id": board_id,
        "board": board_name,
        "fw": fw,
        "uptime_ms": uptime_ms,
        "seq": seq,
        "found": len(networks),
        "networks": ordered[:MAX_NETWORKS],
    }


def encode_payload(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":"))


def should_break(rng: random.Random, bad_msg_rate: float) -> bool:
    """True for the share of scans that are sent broken on purpose."""
    return rng.random() < bad_msg_rate


def break_payload(payload: dict, rng: random.Random) -> tuple[str, str]:
    """Return (broken message text, kind of breakage)."""
    kind = rng.choice(BREAK_KINDS)
    if kind == "unknown enc" and not payload["networks"]:
        kind = "missing field"

    if kind == "invalid JSON":
        text = encode_payload(payload)
        return text[: len(text) // 2], kind

    broken = dict(payload)
    if kind == "missing field":
        missing = rng.choice(REQUIRED_FIELDS)
        del broken[missing]
        return encode_payload(broken), f"{kind} {missing}"

    networks = [dict(n) for n in payload["networks"]]
    networks[rng.randrange(len(networks))]["enc"] = UNKNOWN_ENC
    broken["networks"] = networks
    return encode_payload(broken), kind


class FakeBoard:
    """A fake board: produces one scan message per call, seq 0, 1, 2, ..."""

    def __init__(
        self,
        board_id: str,
        board_name: str,
        fw: str,
        networks: int,
        seed: int,
        bad_msg_rate: float = 0.0,
        pool: list[AccessPoint] | None = None,
    ) -> None:
        self.board_id = board_id
        self.board_name = board_name
        self.fw = fw
        self.bad_msg_rate = bad_msg_rate
        self.seq = 0
        self._pool = pool if pool is not None else build_pool()
        self._rng = random.Random(seed)
        # Separate generator, so BAD_MSG_RATE does not change the scans themselves.
        self._bad_rng = random.Random(f"{seed}:bad")
        self._state = new_board_state(self._pool, networks, self._rng)

    def next_scan(self, uptime_ms: int) -> ScanMessage:
        if self.seq > 0:
            step(self._state, self._rng)
        networks = scan_networks(self._state, self._pool)
        payload = build_payload(
            self.board_id, self.board_name, self.fw, uptime_ms, self.seq, networks
        )
        if should_break(self._bad_rng, self.bad_msg_rate):
            text, broken = break_payload(payload, self._bad_rng)
        else:
            text, broken = encode_payload(payload), None
        message = ScanMessage(seq=self.seq, found=payload["found"], text=text, broken=broken)
        self.seq += 1
        return message


def status_topic(prefix: str, board_id: str) -> str:
    return f"{prefix}/{board_id}/status"


def scan_topic(prefix: str, board_id: str) -> str:
    return f"{prefix}/{board_id}/scan"
