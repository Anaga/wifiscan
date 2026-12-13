"""Entry point: python -m fake_esp"""

import logging
import os
import socket
import sys

from fake_esp import __version__
from fake_esp.app import Runner, install_signal_handlers
from fake_esp.board_id import BoardIdError, resolve_board_id, seed_from_board_id
from fake_esp.config import ConfigError, load_config
from fake_esp.scan import FakeBoard

log = logging.getLogger("fake_esp")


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

    try:
        board_id, source = resolve_board_id(config.board_id, socket.gethostname())
    except BoardIdError as exc:
        log.error("configuration error: %s", exc)
        return 2
    seed = config.seed if config.seed is not None else seed_from_board_id(board_id)
    log.info("fake-esp %s starting, board id %s (from %s), seed %d",
             __version__, board_id, source, seed)
    log.info(
        "broker %s:%d, topics %s/%s/#, interval %g s, networks %d, bad msg rate %g, "
        "offline after %s",
        config.mqtt_host, config.mqtt_port, config.topic_prefix, board_id, config.interval_s,
        config.networks, config.bad_msg_rate,
        f"{config.offline_after_s:g} s" if config.offline_after_s > 0 else "never",
    )

    board = FakeBoard(
        board_id=board_id,
        board_name=config.board_name,
        fw=__version__,
        networks=config.networks,
        seed=seed,
        bad_msg_rate=config.bad_msg_rate,
    )
    runner = Runner(config, board)
    install_signal_handlers(runner)
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
