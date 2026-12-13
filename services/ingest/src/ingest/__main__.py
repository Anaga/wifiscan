"""Entry point: python -m ingest"""

import logging
import os
import sys

from ingest import __version__
from ingest.app import Runner, install_signal_handlers
from ingest.config import ConfigError, load_config, safe_url

log = logging.getLogger("ingest")


def setup_logging(level: str) -> None:
    logging.basicConfig(
        stream=sys.stdout,
        level=level,
        format="%(asctime)s %(levelname)s %(message)s",
    )


def main() -> int:
    try:
        config = load_config(os.environ)
    except ConfigError as exc:
        setup_logging("INFO")
        log.error("configuration error: %s", exc)
        return 2
    setup_logging(config.log_level)
    log.info("ingest %s starting", __version__)
    log.info(
        "broker %s:%d, topics %s/+/scan and %s/+/status, database %s",
        config.mqtt_host, config.mqtt_port, config.topic_prefix, config.topic_prefix,
        safe_url(config.database_url),
    )
    runner = Runner(config)
    install_signal_handlers(runner)
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
