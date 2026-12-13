"""Database access: one short connection per request.

No pool on purpose: the api keeps no state between requests, a database that
was away is used again as soon as it is back, and errors carry the real reason.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

import psycopg

from api import queries
from api.config import safe_url

CONNECT_TIMEOUT_S = 2
STATEMENT_TIMEOUT_MS = 5000


class DatabaseUnavailableError(Exception):
    """The database cannot answer. str() is the reason, safe to show to clients."""


def _reason(exc: Exception) -> str:
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


class Database:
    def __init__(self, url: str, connect_timeout: int = CONNECT_TIMEOUT_S,
                 extra_options: str = "") -> None:
        self.url = url
        self.connect_timeout = connect_timeout
        # Server settings for every session, e.g. "-c search_path=x" in tests.
        self.options = f"-c statement_timeout={STATEMENT_TIMEOUT_MS} {extra_options}".strip()

    @contextmanager
    def _connection(self) -> Iterator[psycopg.Connection]:
        try:
            with psycopg.connect(
                self.url,
                connect_timeout=self.connect_timeout,
                application_name="wifiscan-api",
                options=self.options,
                autocommit=True,
            ) as conn:
                yield conn
        except psycopg.errors.UndefinedTable as exc:
            raise DatabaseUnavailableError(
                f"tables do not exist yet, ingest creates them at start ({_reason(exc)})"
            ) from None
        except psycopg.Error as exc:
            reason = _reason(exc).replace(self.url, safe_url(self.url))
            raise DatabaseUnavailableError(f"database not available: {reason}") from None

    def ping(self) -> None:
        with self._connection() as conn:
            queries.ping(conn)

    def boards(self) -> list[dict]:
        with self._connection() as conn:
            return queries.fetch_boards(conn)

    def network_rows(self, since: datetime, board: str | None) -> list[dict]:
        with self._connection() as conn:
            return queries.fetch_network_rows(conn, since, board)
