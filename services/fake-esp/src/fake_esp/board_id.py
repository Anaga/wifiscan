"""Board id: taken from BOARD_ID or derived from the hostname."""

import hashlib
import re

BOARD_ID_RE = re.compile(r"^esp-[0-9a-f]{4}$")


class BoardIdError(ValueError):
    """BOARD_ID does not have the contract format."""


def derive_board_id(hostname: str) -> str:
    """Return 'esp-' + the first 4 hex characters of the SHA-256 of the hostname."""
    digest = hashlib.sha256(hostname.encode("utf-8")).hexdigest()
    return f"esp-{digest[:4]}"


def resolve_board_id(configured: str, hostname: str) -> tuple[str, str]:
    """Return (board id, where it came from).

    A configured id wins and must match the contract format. Without one,
    the id is derived from the hostname, so copies on different hosts or in
    different containers get different ids without any configuration.
    """
    if configured:
        if not BOARD_ID_RE.match(configured):
            raise BoardIdError(
                f"BOARD_ID={configured!r} is invalid: expected 'esp-' and 4 lowercase "
                "hex characters, e.g. esp-3fa2"
            )
        return configured, "BOARD_ID"
    return derive_board_id(hostname), f"hostname {hostname!r}"


def seed_from_board_id(board_id: str) -> int:
    """Default random seed, stable for a given board id."""
    return int(hashlib.sha256(board_id.encode("utf-8")).hexdigest()[:8], 16)
