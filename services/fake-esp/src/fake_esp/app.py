"""MQTT layer: a thin loop around FakeBoard. All decisions live in scan.py."""

import logging
import signal
import threading
import time

import paho.mqtt.client as mqtt

from fake_esp.config import Config
from fake_esp.scan import FakeBoard, scan_topic, status_topic

log = logging.getLogger("fake_esp")

RETRY_S = 5.0
CONNECT_TIMEOUT_S = 1.5
LOOP_TIMEOUT_S = 0.2
SHUTDOWN_TIMEOUT_S = 1.0
KEEPALIVE_S = 30


class Runner:
    def __init__(self, config: Config, board: FakeBoard, clock=time.monotonic) -> None:
        self.config = config
        self.board = board
        self.clock = clock
        self.status_topic = status_topic(config.topic_prefix, board.board_id)
        self.scan_topic = scan_topic(config.topic_prefix, board.board_id)
        self._stop = threading.Event()
        self._connected = False  # CONNACK accepted
        self._socket_open = False

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=board.board_id,
            protocol=mqtt.MQTTv311,
        )
        client.connect_timeout = CONNECT_TIMEOUT_S
        if config.mqtt_user:
            client.username_pw_set(config.mqtt_user, config.mqtt_password or None)
        client.will_set(self.status_topic, "offline", qos=1, retain=True)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        self.client = client

    def stop(self, *_args) -> None:
        self._stop.set()

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties) -> None:
        if reason_code.is_failure:
            log.warning("broker refused the connection: %s", reason_code)
            return
        self._connected = True
        log.info(
            "connected to %s:%d as %s",
            self.config.mqtt_host, self.config.mqtt_port, self.config.mqtt_user or "anonymous",
        )
        client.publish(self.status_topic, "online", qos=1, retain=True)
        log.info("%s | status online (retained) on %s", self.board.board_id, self.status_topic)

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties) -> None:
        self._connected = False
        log.debug("disconnected: %s", reason_code)

    def _wait_retry(self) -> None:
        log.info("retry in %.0f s", RETRY_S)
        self._stop.wait(RETRY_S)

    def run(self) -> int:
        cfg = self.config
        started = self.clock()
        next_scan = started

        while not self._stop.is_set():
            now = self.clock()
            if cfg.offline_after_s > 0 and now - started >= cfg.offline_after_s:
                self._die()
                return 0

            if not self._socket_open:
                try:
                    self.client.connect(cfg.mqtt_host, cfg.mqtt_port, keepalive=KEEPALIVE_S)
                    self._socket_open = True
                except (OSError, ValueError) as exc:
                    log.warning(
                        "cannot connect to broker %s:%d: %s", cfg.mqtt_host, cfg.mqtt_port, exc
                    )
                    self._wait_retry()
                    continue

            timeout = LOOP_TIMEOUT_S
            if self._connected:
                timeout = max(0.0, min(timeout, next_scan - now))
            rc = self.client.loop(timeout=timeout)
            if rc != mqtt.MQTT_ERR_SUCCESS:
                self._socket_open = False
                self._connected = False
                log.warning(
                    "connection to broker %s:%d lost: %s",
                    cfg.mqtt_host, cfg.mqtt_port, mqtt.error_string(rc),
                )
                self._wait_retry()
                continue

            now = self.clock()
            if self._connected and now >= next_scan:
                self._publish_scan(int((now - started) * 1000))
                next_scan += cfg.interval_s
                if next_scan <= now:  # fell behind, e.g. after a reconnect
                    next_scan = now + cfg.interval_s

        self._shutdown()
        return 0

    def _publish_scan(self, uptime_ms: int) -> None:
        msg = self.board.next_scan(uptime_ms)
        prefix = f"{self.board.board_id} | scan #{msg.seq} | {msg.found} networks"
        info = self.client.publish(self.scan_topic, msg.text, qos=0, retain=False)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            log.error("%s | publish failed: %s", prefix, mqtt.error_string(info.rc))
        elif msg.broken:
            log.warning("%s | published BROKEN on purpose (%s)", prefix, msg.broken)
        else:
            log.info("%s | published", prefix)

    def _shutdown(self) -> None:
        board_id = self.board.board_id
        log.info("%s | stop signal received, going offline", board_id)
        if self._socket_open and self._connected:
            info = self.client.publish(self.status_topic, "offline", qos=1, retain=True)
            deadline = self.clock() + SHUTDOWN_TIMEOUT_S
            while not info.is_published() and self.clock() < deadline:
                if self.client.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    break
            if info.is_published():
                log.info("%s | status offline (retained) on %s", board_id, self.status_topic)
            else:
                log.warning("%s | could not confirm offline status before exit", board_id)
        if self._socket_open:
            self.client.disconnect()
        log.info("%s | stopped", board_id)

    def _die(self) -> None:
        """Stop without a clean MQTT disconnect, so the broker publishes the last will."""
        log.warning(
            "%s | OFFLINE_AFTER_S=%g reached, dropping the connection without disconnect "
            "(the broker publishes the last will)",
            self.board.board_id, self.config.offline_after_s,
        )
        sock = self.client.socket()
        if sock is not None:
            sock.close()


def install_signal_handlers(runner: Runner) -> None:
    signal.signal(signal.SIGTERM, runner.stop)
    signal.signal(signal.SIGINT, runner.stop)
