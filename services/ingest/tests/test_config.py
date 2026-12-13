import pytest

from ingest.config import Config, ConfigError, load_config, safe_url


def test_defaults():
    assert load_config({}) == Config(
        mqtt_host="localhost",
        mqtt_port=1883,
        mqtt_user="",
        mqtt_password="",
        topic_prefix="wifiscan",
        database_url="postgresql://localhost:5432/wifiscan",
        log_level="INFO",
    )


def test_values_from_environment():
    config = load_config(
        {
            "MQTT_HOST": "broker",
            "MQTT_PORT": "8883",
            "MQTT_USER": "ingest",
            "MQTT_PASSWORD": "secret",
            "TOPIC_PREFIX": "lab/wifiscan",
            "DATABASE_URL": "postgresql://user:pass@db:5432/wifiscan",
            "LOG_LEVEL": "debug",
        }
    )
    assert config.mqtt_host == "broker"
    assert config.mqtt_port == 8883
    assert config.mqtt_user == "ingest"
    assert config.mqtt_password == "secret"
    assert config.topic_prefix == "lab/wifiscan"
    assert config.database_url == "postgresql://user:pass@db:5432/wifiscan"
    assert config.log_level == "DEBUG"


def test_empty_values_mean_default():
    assert load_config({"MQTT_HOST": "", "DATABASE_URL": " "}) == load_config({})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MQTT_PORT", "abc"),
        ("MQTT_PORT", "0"),
        ("MQTT_PORT", "70000"),
        ("TOPIC_PREFIX", "wifiscan/#"),
        ("TOPIC_PREFIX", "/wifiscan"),
        ("DATABASE_URL", "mysql://db/wifiscan"),
        ("LOG_LEVEL", "LOUD"),
    ],
)
def test_invalid_values_are_rejected(name, value):
    with pytest.raises(ConfigError, match=name):
        load_config({name: value})


def test_invalid_database_url_error_hides_the_password():
    with pytest.raises(ConfigError) as info:
        load_config({"DATABASE_URL": "mysql://user:secret@db/wifiscan"})
    assert "secret" not in str(info.value)


def test_safe_url_hides_the_password():
    assert safe_url("postgresql://user:secret@db:5432/x") == "postgresql://user:***@db:5432/x"
    assert safe_url("postgresql://db:5432/x") == "postgresql://db:5432/x"
    assert safe_url("postgresql://user@db/x") == "postgresql://user@db/x"
