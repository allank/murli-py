from __future__ import annotations
import sys
import json
from dataclasses import dataclass
from enum import Enum
from typing import Any, IO


class OutputFormat(Enum):
    TEXT = "text"
    JSON = "json"
    NDJSON = "ndjson"


@dataclass
class ProgressEvent:
    stage: str = ""
    current: int = 0
    total: int = 0
    percent: float = 0.0
    eta_ms: int = 0
    message: str = ""


def _is_tty(stream: IO) -> bool:
    return hasattr(stream, "isatty") and stream.isatty()


class Writer:
    def __init__(
        self,
        stdout: IO | None = None,
        stderr: IO | None = None,
        agent_mode: bool = False,
        output_format: OutputFormat | None = None,
        protocol_version: str = "0.2",
        force: bool = False,
        dry_run: bool = False,
        tool_version: str = "",
    ) -> None:
        self._stdout = stdout if stdout is not None else sys.stdout
        self._stderr = stderr if stderr is not None else sys.stderr
        self._force = force
        self._dry_run = dry_run
        self._protocol_version = protocol_version
        self._tool_version = tool_version
        self._tty = _is_tty(self._stdout) and not agent_mode

        if output_format is not None:
            self._format = output_format
        elif self._tty:
            self._format = OutputFormat.TEXT
        else:
            self._format = OutputFormat.JSON

    def is_tty(self) -> bool:
        return self._tty

    def is_forced(self) -> bool:
        return self._force

    def is_dry_run(self) -> bool:
        return self._dry_run

    def format(self) -> OutputFormat:
        return self._format

    def protocol_version(self) -> str:
        return self._protocol_version

    def _envelope(self, **kwargs: Any) -> dict:
        return {"schema_version": "1.0", "tool_version": self._tool_version, **kwargs}

    def write_success(self, human_text: str, json_payload: Any = None) -> None:
        if self._format == OutputFormat.TEXT:
            print(human_text, file=self._stdout)
        else:
            print(json.dumps(self._envelope(
                status="ok",
                message=human_text,
                result=json_payload if json_payload is not None else {},
            )), file=self._stdout)

    def write_plan(self, human_text: str, plan: Any = None) -> None:
        if self._format == OutputFormat.TEXT:
            print(human_text, file=self._stdout)
        else:
            print(json.dumps(self._envelope(
                status="plan",
                message=human_text,
                plan=plan if plan is not None else {},
            )), file=self._stdout)

    def flush(self) -> None:
        self._stdout.flush()
        self._stderr.flush()
