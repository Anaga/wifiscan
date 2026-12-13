import pytest

from fake_esp.config import Config, ConfigError, load_config


def test_defaults():
    assert load_config({}) == Config(
        mqtt_host="localhost",
        mqtt_port=1883,
        mqtt_user="",
        mqtt_password="",
        topic_prefix="wifiscan",
        board_id="",
        board_name="fake",
        interval_s=10.0,
        networks=8,
        bad_msg_rate=0.0,
        offline_after_s=0.0,
        seed=None,
        log_level="INFO",
    )


def test_values_from_environment():
    config = load_config(
        {
            "MQTT_HOST": "broker",
            "MQTT_PORT": "8883",
            "MQTT_USER": "board",
            "MQTT_PASSWORD": "secret",
            "TOPIC_PREFIX": "lab/wifiscan",
            "BOARD_ID": "esp-3fa2",
            "BOARD_NAME": "fake-2",
            "INTERVAL_S": "2.5",
            "NETWORKS": "35",
            "BAD_MSG_RATE": "0.25",
            "OFFLINE_AFTER_S": "30",
            "SEED": "42",
            "LOG_LEVEL": "debug",
        }
    )
    assert config.mqtt_host == "broker"
    assert config.mqtt_port == 8883
    assert config.mqtt_user == "board"
    assert config.mqtt_password == "secret"
    assert config.topic_prefix == "lab/wifiscan"
    assert config.board_id == "esp-3fa2"
    assert config.board_name == "fake-2"
    assert config.interval_s == 2.5
    assert config.networks == 35
    assert config.bad_msg_rate == 0.25
    assert config.offline_after_s == 30.0
    assert config.seed == 42
    assert config.log_level == "DEBUG"


def test_empty_values_mean_default():
    assert load_config({"MQTT_HOST": "", "MQTT_USER": "", "SEED": ""}) == load_config({})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MQTT_PORT", "abc"),
        ("MQTT_PORT", "0"),
        ("MQTT_PORT", "70000"),
        ("INTERVAL_S", "0"),
        ("NETWORKS", "-1"),
        ("NETWORKS", "1000"),
        ("BAD_MSG_RATE", "1.5"),
        ("BAD_MSG_RATE", "nan"),
        ("OFFLINE_AFTER_S", "-5"),
        ("SEED", "x"),
        ("TOPIC_PREFIX", "wifiscan/#"),
        ("TOPIC_PREFIX", "wifiscan/"),
        ("LOG_LEVEL", "LOUD"),
    ],
)
def test_invalid_values_are_rejected(name, value):
    with pytest.raises(ConfigError, match=name):
        load_config({name: value})
