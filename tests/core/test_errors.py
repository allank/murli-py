from murli._core.errors import AgentError


def test_user_error_defaults():
    err = AgentError.user_error("bad input", "try --help")
    assert err.code == 1
    assert err.error_type == "user_error"
    assert err.message == "bad input"
    assert err.suggestion == "try --help"
    assert err.recoverable is False


def test_tool_error_defaults():
    err = AgentError.tool_error("internal failure")
    assert err.code == 2
    assert err.error_type == "tool_error"
    assert err.message == "internal failure"


def test_custom_error_fields():
    err = AgentError(
        code=429,
        error_type="rate_limit",
        message="too many requests",
        recoverable=True,
        retry_after_ms=5000,
        valid_values=["slow", "fast"],
        doc_url="https://example.com/docs",
        field_name="--rate",
    )
    assert err.code == 429
    assert err.recoverable is True
    assert err.retry_after_ms == 5000
    assert err.valid_values == ["slow", "fast"]
    assert err.doc_url == "https://example.com/docs"
    assert err.field_name == "--rate"


def test_agent_error_is_exception():
    err = AgentError.user_error("oops")
    assert isinstance(err, Exception)


def test_schema_version_and_tool_version_default_empty():
    err = AgentError.user_error("x")
    assert err.schema_version == ""
    assert err.tool_version == ""
