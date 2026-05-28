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
