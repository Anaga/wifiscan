"""Settings, read from environment variables only."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit


class ConfigError(ValueError):
    """A setting has an invalid value."""


@dataclass(frozen=True)
class Config:
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_user: str = ""
    mqtt_password: str = ""
    topic_prefix: str = "wifiscan"
    database_url: str = "postgresql://localhost:5432/wifiscan"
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
    """The database URL without the password, for log lines."""
    parts = urlsplit(url)
    if parts.password is None:
        return url
    netloc = parts.netloc.rsplit("@", 1)[1]
    user = parts.username or ""
    return urlunsplit(parts._replace(netloc=f"{user}:***@{netloc}"))


def load_config(env: Mapping[str, str]) -> Config:
    """Build the configuration from an environment mapping (usually os.environ)."""
    defaults = Config()

    topic_prefix = _get(env, "TOPIC_PREFIX") or defaults.topic_prefix
    if any(ch in topic_prefix for ch in "#+") or topic_prefix.startswith("/") \
            or topic_prefix.endswith("/"):
        raise ConfigError(
            f"TOPIC_PREFIX={topic_prefix!r} is invalid: no '#' or '+', no leading or trailing '/'"
        )

    database_url = _get(env, "DATABASE_URL") or defaults.database_url
    if urlsplit(database_url).scheme not in ("postgresql", "postgres"):
        raise ConfigError(
            f"DATABASE_URL={safe_url(database_url)!r} is invalid: expected "
            "postgresql://user:password@host:5432/database"
        )

    log_level = (_get(env, "LOG_LEVEL") or defaults.log_level).upper()
    if log_level not in logging.getLevelNamesMapping():
        raise ConfigError(f"LOG_LEVEL={log_level!r} is not a logging level")

    return Config(
        mqtt_host=_get(env, "MQTT_HOST") or defaults.mqtt_host,
        mqtt_port=_int(env, "MQTT_PORT", defaults.mqtt_port, 1, 65535),
        mqtt_user=_get(env, "MQTT_USER") or "",
        mqtt_password=env.get("MQTT_PASSWORD", ""),
        topic_prefix=topic_prefix,
        database_url=database_url,
        log_level=log_level,
    )
