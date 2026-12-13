"""Entry point: python -m api"""

import logging
import os
import sys

import uvicorn

from api import __version__
from api.app import create_app
from api.config import ConfigError, load_config, safe_url
from api.db import Database

log = logging.getLogger("api")


def setup_logging(level: str) -> None:
    logging.basicConfig(
        stream=sys.stdout,
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )


def main() -> int:
    try:
        config = load_config(os.environ)
    except ConfigError as exc:
        setup_logging("INFO")
        log.error("configuration error: %s", exc)
        return 2
    setup_logging(config.log_level)
    log.info(
        "api %s starting: version %s, color %s, git sha %s, database %s, "
        "network ttl %d s, stale after %d s",
        __version__, config.app_version, config.app_color, config.git_sha,
        safe_url(config.database_url), config.network_ttl_s, config.stale_after_s,
    )
    app = create_app(config, Database(config.database_url))
    # log_config=None: uvicorn's loggers go through the root logger, to stdout.
    uvicorn.run(app, host=config.host, port=config.port, log_config=None,
                timeout_graceful_shutdown=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
