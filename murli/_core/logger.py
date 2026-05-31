from __future__ import annotations
import json
import re
import time
from typing import IO

_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


def _strip_ansi(s: str) -> str:
    return _ANSI_RE.sub("", s)


class Logger:
    def __init__(self, writer: IO, is_tty: bool) -> None:
        self._writer = writer
        self._is_tty = is_tty
        self._last_line: str = ""
        self._logged_at: float = 0.0
        self._dup_count: int = 0
        self._is_progress: bool = False

    def log(self, line: str) -> None:
        if self._is_tty:
            print(line, file=self._writer)
            return
        line = _strip_ansi(line)
        if line == self._last_line and not self._is_progress:
            self._dup_count += 1
            return
        self.flush()
        self._last_line = line
        self._logged_at = time.time()
        self._dup_count = 0
        self._is_progress = False

    def log_progress(self, line: str) -> None:
        if self._is_tty:
            print(f"\r\033[K{line}", end="", file=self._writer)
            return
        line = _strip_ansi(line)
        if line == self._last_line and self._is_progress:
            self._dup_count += 1
            return
        self.flush()
        self._last_line = line
        self._logged_at = time.time()
        self._dup_count = 0
        self._is_progress = True

    def flush(self) -> None:
        if self._is_tty or not self._last_line:
            return
        level = "progress" if self._is_progress else "info"
        ts = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(self._logged_at))
        entry: dict = {"ts": ts, "level": level, "msg": self._last_line}
        if self._dup_count > 0:
            entry["repeated"] = self._dup_count
        print(json.dumps(entry, ensure_ascii=False), file=self._writer)
        self._last_line = ""
        self._dup_count = 0
        self._is_progress = False


def new_logger(writer: IO, is_tty: bool) -> Logger:
    return Logger(writer=writer, is_tty=is_tty)
