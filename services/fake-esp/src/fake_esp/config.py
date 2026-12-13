"""Settings, read from environment variables only."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass

from fake_esp.scan import POOL_SIZE


class ConfigError(ValueError):
    """A setting has an invalid value."""


@dataclass(frozen=True)
class Config:
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_user: str = ""
    mqtt_password: str = ""
    topic_prefix: str = "wifiscan"
    board_id: str = ""
    board_name: str = "fake"
    interval_s: float = 10.0
    networks: int = 8
    bad_msg_rate: float = 0.0
    offline_after_s: float = 0.0
    seed: int | None = None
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
    _check_range(name, value, minimum, maximum)
    return value


def _float(env, name, default, minimum=None, maximum=None):
    raw = _get(env, name)
    if raw is None:
        return default
    try:
        value = float(raw)
    except ValueError:
        raise ConfigError(f"{name}={raw!r} is not a number") from None
    if value != value:  # NaN
        raise ConfigError(f"{name}={raw!r} is not a number")
    _check_range(name, value, minimum, maximum)
    return value


def _check_range(name, value, minimum, maximum):
    if minimum is not None and value < minimum:
        raise ConfigError(f"{name}={value} is too small, minimum is {minimum}")
    if maximum is not None and value > maximum:
        raise ConfigError(f"{name}={value} is too large, maximum is {maximum}")


def load_config(env: Mapping[str, str]) -> Config:
    """Build the configuration from an environment mapping (usually os.environ)."""
    defaults = Config()

    topic_prefix = _get(env, "TOPIC_PREFIX") or defaults.topic_prefix
    if any(ch in topic_prefix for ch in "#+") or topic_prefix.startswith("/") \
            or topic_prefix.endswith("/"):
        raise ConfigError(
            f"TOPIC_PREFIX={topic_prefix!r} is invalid: no '#' or '+', no leading or trailing '/'"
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
        board_id=_get(env, "BOARD_ID") or "",
        board_name=_get(env, "BOARD_NAME") or defaults.board_name,
        interval_s=_float(env, "INTERVAL_S", defaults.interval_s, 0.1),
        networks=_int(env, "NETWORKS", defaults.networks, 0, POOL_SIZE),
        bad_msg_rate=_float(env, "BAD_MSG_RATE", defaults.bad_msg_rate, 0.0, 1.0),
        offline_after_s=_float(env, "OFFLINE_AFTER_S", defaults.offline_after_s, 0.0),
        seed=_int(env, "SEED", None),
        log_level=log_level,
    )
