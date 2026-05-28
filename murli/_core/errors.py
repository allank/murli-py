from __future__ import annotations
from dataclasses import dataclass, field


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
        return AgentError(code=1, error_type="user_error", message=message, suggestion=suggestion)

    @staticmethod
    def tool_error(message: str) -> AgentError:
        return AgentError(code=2, error_type="tool_error", message=message)
