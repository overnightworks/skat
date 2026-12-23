import logging
import threading
from contextlib import contextmanager
from typing import TYPE_CHECKING

from skat.host.main import streams_ending_server, uvicorn_options
from tests.support.polling import poll_until

if TYPE_CHECKING:
    from collections.abc import Iterator

    from fastapi import FastAPI
    from uvicorn import Server

    from skat.web.settings import ServerSettings

STARTED_WITHIN_SECONDS = 10


def started_server(app: FastAPI, settings: ServerSettings) -> tuple[Server, threading.Thread]:
    """Skat's server on a thread of this process, serving `app` once it has started; the caller ends it with
    `should_exit` and joins the thread.
    """
    server = streams_ending_server(app, **uvicorn_options(settings))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    poll_until(lambda: server.started, within=STARTED_WITHIN_SECONDS, what="skat's server start")
    return server, thread


class _CollectingHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


@contextmanager
def uvicorn_errors() -> Iterator[list[logging.LogRecord]]:
    """The records of the errors uvicorn's server logs inside the block, filled as they are logged."""
    handler = _CollectingHandler()
    # uvicorn's own logging setup stops its loggers from propagating, so the handler goes on its logger.
    logger = logging.getLogger("uvicorn.error")
    logger.addHandler(handler)
    try:
        yield handler.records
    finally:
        logger.removeHandler(handler)
