from io import StringIO
from murli._core.logger import Logger, new_logger


def test_log_writes_to_writer():
    out = StringIO()
    logger = Logger(writer=out, is_tty=True)
    logger.log("hello world")
    assert "hello world" in out.getvalue()


def test_log_progress_writes_to_writer():
    out = StringIO()
    logger = Logger(writer=out, is_tty=True)
    logger.log_progress("50% done")
    assert "50% done" in out.getvalue()


def test_flush_does_not_raise():
    out = StringIO()
    logger = Logger(writer=out, is_tty=True)
    logger.log("x")
    logger.flush()


def test_new_logger_returns_logger():
    out = StringIO()
    logger = new_logger(writer=out, is_tty=False)
    assert isinstance(logger, Logger)
