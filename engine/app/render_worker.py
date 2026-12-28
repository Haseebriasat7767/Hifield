"""Dedicated process entrypoint for the FFmpeg render queue."""
from __future__ import annotations

import logging
import signal
import threading

from .render import run_render_worker

logging.basicConfig(
    level="INFO",
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
_STOP = threading.Event()


def _stop(*_args) -> None:
    _STOP.set()


def main() -> None:
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    logging.getLogger("hifield.render_worker").info("Dedicated render worker started")
    run_render_worker(_STOP)
    logging.getLogger("hifield.render_worker").info("Dedicated render worker stopped")


if __name__ == "__main__":
    main()
