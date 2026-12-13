import pytest

from api.config import Config, ConfigError, load_config, safe_url


def test_defaults():
    assert load_config({}) == Config(
        database_url="postgresql://localhost:5432/wifiscan",
        host="0.0.0.0",
        port=8000,
        app_version="0.0.0-dev",
        app_color="blue",
        git_sha="unknown",
        network_ttl_s=60,
        stale_after_s=30,
        log_level="INFO",
    )


def test_values_from_environment():
    config = load_config(
        {
            "DATABASE_URL": "postgresql://user:pass@db:5432/wifiscan",
            "HOST": "127.0.0.1",
            "PORT": "9000",
            "APP_VERSION": "1.2.3",
            "APP_COLOR": "#2e7d32",
            "GIT_SHA": "a24112d",
            "NETWORK_TTL_S": "120",
            "STALE_AFTER_S": "15",
            "LOG_LEVEL": "warning",
        }
    )
    assert config == Config(
        database_url="postgresql://user:pass@db:5432/wifiscan",
        host="127.0.0.1",
        port=9000,
        app_version="1.2.3",
        app_color="#2e7d32",
        git_sha="a24112d",
        network_ttl_s=120,
        stale_after_s=15,
        log_level="WARNING",
    )


def test_empty_values_mean_default():
    assert load_config({"APP_COLOR": "", "PORT": " "}) == load_config({})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("PORT", "http"),
        ("PORT", "0"),
        ("NETWORK_TTL_S", "0"),
        ("STALE_AFTER_S", "-1"),
        ("APP_COLOR", "red; display:none"),
        ("APP_COLOR", "#12345"),
        ("DATABASE_URL", "sqlite:///x.db"),
        ("LOG_LEVEL", "LOUD"),
    ],
)
def test_invalid_values_are_rejected(name, value):
    with pytest.raises(ConfigError, match=name):
        load_config({name: value})


def test_safe_url_hides_the_password():
    assert safe_url("postgresql://user:secret@db:5432/x") == "postgresql://user:***@db:5432/x"
    assert safe_url("postgresql://db/x") == "postgresql://db/x"
