"""MQTT and database loops: thin layers around messages.py and db.py.

The main thread runs the MQTT client and puts valid messages into a bounded
queue. A writer thread takes them out and stores them. So a slow or lost
database never blocks the broker connection, and the other way round.
"""

import contextlib
import logging
import queue
import signal
import threading
import time
from datetime import UTC, datetime

import paho.mqtt.client as mqtt
import psycopg

from ingest import db
from ingest.config import Config, safe_url
from ingest.contract import topic_filters
from ingest.messages import InvalidMessage, ScanMessage, StatusMessage, parse_message
from ingest.stats import Stats, summary_line

log = logging.getLogger("ingest")

RETRY_S = 5.0
CONNECT_TIMEOUT_S = 1.5
LOOP_TIMEOUT_S = 0.2
KEEPALIVE_S = 30
SUMMARY_EVERY_S = 60.0
QUEUE_SIZE = 10_000
WRITER_JOIN_S = 1.0


def error_reason(exc: Exception) -> str:
    """First line of an exception message, for one-line logs."""
    text = str(exc).strip()
    return text.splitlines()[0] if text else type(exc).__name__


class Writer(threading.Thread):
    """Stores queued messages. Reconnects every RETRY_S while the database is away."""

    def __init__(self, config: Config, inbox: queue.Queue, stats: Stats,
                 stop: threading.Event) -> None:
        super().__init__(name="writer", daemon=True)
        self.config = config
        self.inbox = inbox
        self.stats = stats
        self.stop = stop
        self._conn: psycopg.Connection | None = None

    def _connect(self) -> bool:
        url = safe_url(self.config.database_url)
        try:
            self._conn = db.connect(self.config.database_url)
            db.ensure_schema(self._conn)
        except psycopg.Error as exc:
            reason = error_reason(exc)
            log.warning("cannot use database %s: %s", url, reason)
            self.stats.error(f"database: {reason}")
            self._close()
            return False
        log.info("connected to database %s, schema ready", url)
        return True

    def _close(self) -> None:
        if self._conn is not None:
            with contextlib.suppress(psycopg.Error):
                self._conn.close()
            self._conn = None

    def _wait_retry(self) -> None:
        log.info("database retry in %.0f s (%d messages queued)", RETRY_S, self.inbox.qsize())
        self.stop.wait(RETRY_S)

    def run(self) -> None:
        pending: ScanMessage | StatusMessage | None = None
        while not self.stop.is_set():
            if self._conn is None and not self._connect():
                self._wait_retry()
                continue
            if pending is None:
                try:
                    pending = self.inbox.get(timeout=LOOP_TIMEOUT_S)
                except queue.Empty:
                    continue
            try:
                db.store(self._conn, pending)
            except psycopg.Error as exc:
                reason = error_reason(exc)
                self.stats.error(f"database: {reason}")
                if self._conn.broken or self._conn.closed:
                    log.warning("connection to database lost: %s", reason)
                    self._close()
                    self._wait_retry()
                    continue  # keep the message and try again
                log.error("%s | not stored: %s", pending.describe(), reason)
                pending = None
                continue
            self.stats.stored()
            log.info("%s | stored", pending.describe())
            pending = None
        self._close()


class Runner:
    def __init__(self, config: Config, clock=time.monotonic) -> None:
        self.config = config
        self.clock = clock
        self.stats = Stats()
        self.inbox: queue.Queue = queue.Queue(maxsize=QUEUE_SIZE)
        self._stop = threading.Event()
        self._socket_open = False
        self.writer = Writer(config, self.inbox, self.stats, self._stop)

        client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id="",
            clean_session=True,
            protocol=mqtt.MQTTv311,
        )
        client.connect_timeout = CONNECT_TIMEOUT_S
        if config.mqtt_user:
            client.username_pw_set(config.mqtt_user, config.mqtt_password or None)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        self.client = client

    def stop(self, *_args) -> None:
        self._stop.set()

    def _on_connect(self, client, _userdata, _flags, reason_code, _properties) -> None:
        if reason_code.is_failure:
            log.warning("broker refused the connection: %s", reason_code)
            self.stats.error(f"broker: {reason_code}")
            return
        topics = topic_filters(self.config.topic_prefix)
        client.subscribe([(topic, 1) for topic in topics])
        log.info(
            "connected to broker %s:%d as %s, subscribed to %s",
            self.config.mqtt_host, self.config.mqtt_port,
            self.config.mqtt_user or "anonymous", ", ".join(topics),
        )

    def _on_disconnect(self, _client, _userdata, _flags, reason_code, _properties) -> None:
        log.debug("disconnected: %s", reason_code)

    def _on_message(self, _client, _userdata, message) -> None:
        msg = parse_message(
            self.config.topic_prefix, message.topic, message.payload,
            bool(message.retain), datetime.now(UTC),
        )
        if isinstance(msg, InvalidMessage):
            self.stats.invalid()
            log.warning("invalid message on %s: %s", msg.topic, msg.reason)
            return
        try:
            self.inbox.put_nowait(msg)
        except queue.Full:
            self.stats.dropped()
            log.warning("%s | dropped: queue full (%d), database too slow or away",
                        msg.describe(), QUEUE_SIZE)

    def _wait_retry(self) -> None:
        log.info("broker retry in %.0f s", RETRY_S)
        self._stop.wait(RETRY_S)

    def run(self) -> int:
        cfg = self.config
        self.writer.start()
        last_summary_at = self.clock()
        last_summary = self.stats.snapshot()

        while not self._stop.is_set():
            now = self.clock()
            if now - last_summary_at >= SUMMARY_EVERY_S:
                current = self.stats.snapshot()
                log.info(summary_line(current, last_summary, self.inbox.qsize(),
                                      now - last_summary_at))
                last_summary, last_summary_at = current, now

            if not self._socket_open:
                try:
                    self.client.connect(cfg.mqtt_host, cfg.mqtt_port, keepalive=KEEPALIVE_S)
                    self._socket_open = True
                except (OSError, ValueError) as exc:
                    log.warning("cannot connect to broker %s:%d: %s",
                                cfg.mqtt_host, cfg.mqtt_port, exc)
                    self.stats.error(f"broker: {exc}")
                    self._wait_retry()
                    continue

            rc = self.client.loop(timeout=LOOP_TIMEOUT_S)
            if rc != mqtt.MQTT_ERR_SUCCESS:
                self._socket_open = False
                reason = mqtt.error_string(rc)
                log.warning("connection to broker %s:%d lost: %s",
                            cfg.mqtt_host, cfg.mqtt_port, reason)
                self.stats.error(f"broker: {reason}")
                self._wait_retry()

        self._shutdown()
        return 0

    def _shutdown(self) -> None:
        log.info("stop signal received, shutting down")
        if self._socket_open:
            self.client.disconnect()
        self.writer.join(timeout=WRITER_JOIN_S)
        left = self.inbox.qsize()
        if left:
            log.warning("%d received messages were not stored", left)
        total = self.stats.snapshot()
        log.info("stopped | stored %d | invalid %d | dropped %d",
                 total.stored, total.invalid, total.dropped)


def install_signal_handlers(runner: Runner) -> None:
    signal.signal(signal.SIGTERM, runner.stop)
    signal.signal(signal.SIGINT, runner.stop)
