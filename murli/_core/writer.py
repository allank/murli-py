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


VALID_OUTPUT_FORMATS = ["json", "ndjson", "text"]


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
        elif self._format == OutputFormat.NDJSON:
            print(json.dumps(self._envelope(
                status="ok",
                message=human_text,
                result=json_payload if json_payload is not None else {},
            )), file=self._stdout)
        else:
            print(json.dumps(self._envelope(
                status="ok",
                message=human_text,
                result=json_payload if json_payload is not None else {},
            ), indent=2), file=self._stdout)

    def write_plan(self, human_text: str, plan: Any = None) -> None:
        if self._format == OutputFormat.TEXT:
            print(human_text, file=self._stdout)
        elif self._format == OutputFormat.NDJSON:
            print(json.dumps(self._envelope(
                status="plan",
                message=human_text,
                plan=plan if plan is not None else {},
            )), file=self._stdout)
        else:
            print(json.dumps(self._envelope(
                status="plan",
                message=human_text,
                plan=plan if plan is not None else {},
            ), indent=2), file=self._stdout)

    def write_error(self, err: "AgentError") -> None:
        from murli._core.errors import AgentError  # avoid circular at module level
        err.schema_version = "1.0"
        err.tool_version = self._tool_version
        if self._format == OutputFormat.TEXT:
            print(f"Error: {err.message}", file=self._stderr)
            if err.suggestion:
                print(f"Hint:  {err.suggestion}", file=self._stderr)
        else:
            envelope: dict[str, Any] = self._envelope(
                status="error",
                code=err.code,
                error=err.error_type,
                message=err.message,
                suggestion=err.suggestion,
                recoverable=err.recoverable,
            )
            if err.valid_values:
                envelope["valid_values"] = err.valid_values
            if err.retry_after_ms:
                envelope["retry_after_ms"] = err.retry_after_ms
            if err.doc_url:
                envelope["doc_url"] = err.doc_url
            if err.field_name:
                envelope["field"] = err.field_name
            if self._format == OutputFormat.NDJSON:
                print(json.dumps(envelope), file=self._stderr)
            else:
                print(json.dumps(envelope, indent=2), file=self._stderr)
        self.flush()
        sys.exit(err.code)

    def write_event(self, v: Any) -> None:
        if self._format != OutputFormat.TEXT:
            print(json.dumps(v), file=self._stdout)

    def write_progress(self, evt: ProgressEvent) -> None:
        if self._format == OutputFormat.TEXT:
            msg = evt.message or f"{evt.stage}: {evt.current}/{evt.total}"
            print(msg, file=self._stderr)
        else:
            data: dict[str, Any] = {
                "event": "progress",
                "stage": evt.stage,
                "current": evt.current,
                "total": evt.total,
                "percent": evt.percent,
                "eta_ms": evt.eta_ms,
            }
            if evt.message:
                data["message"] = evt.message
            print(json.dumps(data), file=self._stdout)

    def log(self, msg: str) -> None:
        print(msg, file=self._stderr)

    def flush(self) -> None:
        self._stdout.flush()
        self._stderr.flush()
