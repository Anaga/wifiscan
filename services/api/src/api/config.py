"""Settings, read from environment variables only."""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

COLOR_RE = re.compile(r"^(#[0-9a-fA-F]{6}|#[0-9a-fA-F]{3}|[a-zA-Z]{1,30})$")


class ConfigError(ValueError):
    """A setting has an invalid value."""


@dataclass(frozen=True)
class Config:
    database_url: str = "postgresql://localhost:5432/wifiscan"
    host: str = "0.0.0.0"
    port: int = 8000
    app_version: str = "0.0.0-dev"
    app_color: str = "blue"
    git_sha: str = "unknown"
    network_ttl_s: int = 60
    stale_after_s: int = 30
    log_level: str = "INFO"


def _get(env: Mapping[str, str], name: str) -> str | None:
    """Return the stripped value, or None when the variable is unset or empty."""
    value = env.get(name, "").strip()
    return value or None


def _int(env, name, default, minimum=None, maximum=None):
    raw = _get(env, name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name}={raw!r} is not an integer") from None
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name}={value} is too small, minimum is {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{name}={value} is too large, maximum is {maximum}")
    return value


def safe_url(url: str) -> str:
    """The database URL without the password, for log lines and error messages."""
    parts = urlsplit(url)
    if parts.password is None:
        return url
    netloc = parts.netloc.rsplit("@", 1)[1]
    user = parts.username or ""
    return urlunsplit(parts._replace(netloc=f"{user}:***@{netloc}"))


def load_config(env: Mapping[str, str]) -> Config:
    """Build the configuration from an environment mapping (usually os.environ)."""
    defaults = Config()

    database_url = _get(env, "DATABASE_URL") or defaults.database_url
    if urlsplit(database_url).scheme not in ("postgresql", "postgres"):
        raise ConfigError(
            f"DATABASE_URL={safe_url(database_url)!r} is invalid: expected "
            "postgresql://user:password@host:5432/database"
        )

    app_color = _get(env, "APP_COLOR") or defaults.app_color
    if not COLOR_RE.match(app_color):
        raise ConfigError(
            f"APP_COLOR={app_color!r} is invalid: use a CSS color name like 'green' "
            "or a hex color like '#2e7d32'"
        )

    log_level = (_get(env, "LOG_LEVEL") or defaults.log_level).upper()
    if log_level not in logging.getLevelNamesMapping():
        raise ConfigError(f"LOG_LEVEL={log_level!r} is not a logging level")

    return Config(
        database_url=database_url,
        host=_get(env, "HOST") or defaults.host,
        port=_int(env, "PORT", defaults.port, 1, 65535),
        app_version=_get(env, "APP_VERSION") or defaults.app_version,
        app_color=app_color,
        git_sha=_get(env, "GIT_SHA") or defaults.git_sha,
        network_ttl_s=_int(env, "NETWORK_TTL_S", defaults.network_ttl_s, 1),
        stale_after_s=_int(env, "STALE_AFTER_S", defaults.stale_after_s, 1),
        log_level=log_level,
    )
