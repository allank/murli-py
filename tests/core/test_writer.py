import sys
import json
from io import StringIO
import pytest
from murli._core.writer import Writer, OutputFormat, ProgressEvent
from murli._core.errors import AgentError


# ── Task 3: init, OutputFormat, ProgressEvent, state accessors ──────────────

def test_text_format_when_output_format_forced():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    assert w.format() == OutputFormat.TEXT
    assert w.is_tty() is False  # StringIO is not a real TTY


def test_agent_mode_sets_json_format():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    assert w.format() == OutputFormat.JSON
    assert w.is_tty() is False


def test_piped_output_defaults_to_json():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err)
    assert w.format() == OutputFormat.JSON  # StringIO.isatty() is False


def test_dry_run_flag():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, dry_run=True)
    assert w.is_dry_run() is True


def test_force_flag():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, force=True)
    assert w.is_forced() is True


def test_protocol_version_default():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err)
    assert w.protocol_version() == "0.2"


def test_protocol_version_custom():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, protocol_version="1.0")
    assert w.protocol_version() == "1.0"


def test_progress_event_fields():
    evt = ProgressEvent(stage="upload", current=2, total=5, percent=40.0, eta_ms=3000, message="uploading")
    assert evt.stage == "upload"
    assert evt.percent == 40.0


# ── Task 4: write_success and write_plan ────────────────────────────────────

def test_write_success_text_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    w.write_success("deployed", {"env": "prod"})
    assert out.getvalue().strip() == "deployed"


def test_write_success_agent_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    w.write_success("deployed", {"env": "prod"})
    result = json.loads(out.getvalue())
    assert result["status"] == "ok"
    assert result["message"] == "deployed"
    assert result["result"] == {"env": "prod"}
    assert "schema_version" in result
    assert "tool_version" in result


def test_write_success_empty_payload():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    w.write_success("done")
    result = json.loads(out.getvalue())
    assert result["result"] == {}


def test_write_plan_text_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    w.write_plan("would deploy 3 servers", {"count": 3})
    assert out.getvalue().strip() == "would deploy 3 servers"


def test_write_plan_agent_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    w.write_plan("would deploy 3 servers", {"count": 3})
    result = json.loads(out.getvalue())
    assert result["status"] == "plan"
    assert result["plan"] == {"count": 3}
    assert result["message"] == "would deploy 3 servers"


# ── Task 5: write_error ──────────────────────────────────────────────────────

def test_write_error_exits_with_code():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    with pytest.raises(SystemExit) as exc_info:
        w.write_error(AgentError.user_error("bad input"))
    assert exc_info.value.code == 1


def test_write_error_agent_mode_json_envelope():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    with pytest.raises(SystemExit):
        w.write_error(AgentError(
            code=2,
            error_type="tool_error",
            message="disk full",
            suggestion="free space",
            recoverable=False,
        ))
    result = json.loads(out.getvalue())
    assert result["status"] == "error"
    assert result["code"] == 2
    assert result["error"] == "tool_error"
    assert result["message"] == "disk full"
    assert result["suggestion"] == "free space"
    assert result["schema_version"] == "1.0"


def test_write_error_text_mode_prints_to_stderr():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    with pytest.raises(SystemExit):
        w.write_error(AgentError.user_error("bad input", "try --help"))
    assert "bad input" in err.getvalue()
    assert "try --help" in err.getvalue()
    assert out.getvalue() == ""


def test_write_error_sets_schema_version_on_error():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True, tool_version="2.1.0")
    error = AgentError.user_error("x")
    with pytest.raises(SystemExit):
        w.write_error(error)
    assert error.schema_version == "1.0"
    assert error.tool_version == "2.1.0"


def test_write_error_optional_fields_included_when_set():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    with pytest.raises(SystemExit):
        w.write_error(AgentError(
            code=1, error_type="user_error", message="x",
            valid_values=["a", "b"], retry_after_ms=1000,
            doc_url="https://docs.example.com", field_name="--env",
        ))
    result = json.loads(out.getvalue())
    assert result["valid_values"] == ["a", "b"]
    assert result["retry_after_ms"] == 1000
    assert result["doc_url"] == "https://docs.example.com"
    assert result["field"] == "--env"


# ── Task 6: write_event, write_progress, log, flush ─────────────────────────

def test_write_event_agent_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    w.write_event({"event": "chunk", "data": "hello"})
    result = json.loads(out.getvalue())
    assert result["data"] == "hello"


def test_write_event_text_mode_is_noop():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    w.write_event({"event": "chunk", "data": "hello"})
    assert out.getvalue() == ""


def test_write_progress_agent_mode():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, agent_mode=True)
    w.write_progress(ProgressEvent(stage="read", current=1, total=3, percent=33.0, eta_ms=4200))
    result = json.loads(out.getvalue())
    assert result["event"] == "progress"
    assert result["stage"] == "read"
    assert result["current"] == 1
    assert result["total"] == 3
    assert result["percent"] == 33.0
    assert result["eta_ms"] == 4200


def test_write_progress_text_mode_goes_to_stderr():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err, output_format=OutputFormat.TEXT)
    w.write_progress(ProgressEvent(stage="read", current=1, total=3, message="reading files"))
    assert out.getvalue() == ""
    assert "reading files" in err.getvalue()


def test_log_goes_to_stderr():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err)
    w.log("debug message")
    assert "debug message" in err.getvalue()
    assert out.getvalue() == ""


def test_flush_does_not_raise():
    out, err = StringIO(), StringIO()
    w = Writer(stdout=out, stderr=err)
    w.write_success("x")
    w.flush()
