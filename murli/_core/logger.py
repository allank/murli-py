from __future__ import annotations
from typing import IO


class Logger:
    def __init__(self, writer: IO, is_tty: bool) -> None:
        self._writer = writer
        self._is_tty = is_tty

    def log(self, line: str) -> None:
        print(line, file=self._writer)

    def log_progress(self, line: str) -> None:
        print(line, file=self._writer)

    def flush(self) -> None:
        self._writer.flush()


def new_logger(writer: IO, is_tty: bool) -> Logger:
    return Logger(writer=writer, is_tty=is_tty)
