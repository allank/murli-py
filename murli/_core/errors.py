from __future__ import annotations
from dataclasses import dataclass, field

EXIT_OK = 0
EXIT_USER_ERROR = 1
EXIT_TOOL_ERROR = 2
EXIT_PARTIAL = 3
EXIT_TIMEOUT = 4
EXIT_NOT_FOUND = 5
EXIT_PERMISSION = 6
EXIT_CONFLICT = 7
EXIT_RATE_LIMITED = 8
EXIT_CANCELLED = 9


@dataclass
class AgentError(Exception):
    code: int
    error_type: str
    message: str
    suggestion: str = ""
    recoverable: bool = False
    valid_values: list[str] = field(default_factory=list)
    retry_after_ms: int = 0
    doc_url: str = ""
    field_name: str = ""
    schema_version: str = ""
    tool_version: str = ""

    @staticmethod
    def user_error(message: str, suggestion: str = "") -> AgentError:
        return AgentError(
            code=EXIT_USER_ERROR, error_type="user_error",
            message=message, suggestion=suggestion, recoverable=True,
        )

    @staticmethod
    def tool_error(message: str) -> AgentError:
        return AgentError(code=EXIT_TOOL_ERROR, error_type="tool_error", message=message)

    @staticmethod
    def not_found(message: str, suggestion: str = "") -> AgentError:
        return AgentError(
            code=EXIT_NOT_FOUND, error_type="not_found",
            message=message, suggestion=suggestion, recoverable=False,
        )

    @staticmethod
    def permission_error(message: str, suggestion: str = "") -> AgentError:
        return AgentError(
            code=EXIT_PERMISSION, error_type="permission",
            message=message, suggestion=suggestion, recoverable=False,
        )

    @staticmethod
    def timeout_error(message: str) -> AgentError:
        return AgentError(
            code=EXIT_TIMEOUT, error_type="timeout",
            message=message, recoverable=True,
        )

    @staticmethod
    def conflict_error(message: str, suggestion: str = "") -> AgentError:
        return AgentError(
            code=EXIT_CONFLICT, error_type="conflict",
            message=message, suggestion=suggestion, recoverable=False,
        )

    @staticmethod
    def rate_limited(message: str, retry_after_ms: int = 0) -> AgentError:
        return AgentError(
            code=EXIT_RATE_LIMITED, error_type="rate_limited",
            message=message, recoverable=True, retry_after_ms=retry_after_ms,
        )
