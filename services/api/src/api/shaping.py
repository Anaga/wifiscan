"""Turn database rows into API answers. Pure code: no FastAPI, no database."""

from datetime import UTC, datetime

HIDDEN_NAME = "(hidden)"


def board_status(row: dict, now: datetime, stale_after_s: float) -> str:
    """'offline', 'stale' (no scan for more than stale_after_s) or 'online'.

    'offline' needs an offline status message that is newer than the last scan:
    a board that scans again after its last will is clearly back.
    """
    last_scan_at = row["last_scan_at"]
    if row["status"] == "offline" and (
        last_scan_at is None or row["status_at"] is None or row["status_at"] >= last_scan_at
    ):
        return "offline"
    if last_scan_at is None or (now - last_scan_at).total_seconds() > stale_after_s:
        return "stale"
    return "online"


def _iso_utc(then: datetime | None) -> str | None:
    return then.astimezone(UTC).isoformat() if then else None


def _seconds_since(then: datetime | None, now: datetime) -> float | None:
    if then is None:
        return None
    return round(max(0.0, (now - then).total_seconds()), 1)


def shape_boards(rows: list[dict], now: datetime, stale_after_s: float) -> list[dict]:
    """One entry per board, sorted by id."""
    return [
        {
            "id": row["id"],
            "board": row["board"],
            "fw": row["fw"],
            "status": board_status(row, now, stale_after_s),
            "seconds_since_last_message": _seconds_since(row["last_seen"], now),
            "networks": row["last_found"],
            "last_seq": row["last_seq"],
            "last_seen": _iso_utc(row["last_seen"]),
        }
        for row in sorted(rows, key=lambda r: r["id"])
    ]


def shape_networks(rows: list[dict]) -> list[dict]:
    """One entry per BSSID from the latest observation of each (bssid, board) pair.

    best_rssi is the strongest of the boards' latest values. Sorted by best_rssi,
    strongest first, then by bssid.
    """
    by_bssid: dict[str, list[dict]] = {}
    for row in rows:
        by_bssid.setdefault(row["bssid"], []).append(row)

    networks = []
    for bssid, seen in by_bssid.items():
        latest = max(seen, key=lambda r: r["received_at"])
        by_board = sorted(seen, key=lambda r: r["board_id"])
        rssi_by_board = {r["board_id"]: r["rssi"] for r in by_board}
        networks.append(
            {
                "ssid": HIDDEN_NAME if latest["hidden"] else latest["ssid"],
                "hidden": latest["hidden"],
                "bssid": bssid,
                "channel": latest["channel"],
                "enc": latest["enc"],
                "best_rssi": max(rssi_by_board.values()),
                "boards": len(rssi_by_board),
                "rssi_by_board": rssi_by_board,
                "last_seen": _iso_utc(latest["received_at"]),
            }
        )
    networks.sort(key=lambda n: (-n["best_rssi"], n["bssid"]))
    return networks
