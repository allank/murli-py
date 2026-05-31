# tests/test_integration_smoke.py
"""End-to-end smoke tests covering all three frameworks together."""
import json
import argparse
import pytest
from io import StringIO
from murli._core.writer import Writer, OutputFormat
from murli._core.errors import AgentError
from murli._core.profiles import ProfileStore, Profile
from murli._core.schema import Metadata, Example


# ── Core round-trip ──────────────────────────────────────────────────────────

def test_core_success_round_trip():
    out = StringIO()
    w = Writer(stdout=out, stderr=StringIO(), agent_mode=True, tool_version="1.0.0")
    w.write_success("all good", {"count": 42})
    data = json.loads(out.getvalue())
    assert data == {
        "status": "ok",
        "schema_version": "1.0",
        "tool_version": "1.0.0",
        "message": "all good",
        "result": {"count": 42},
    }


def test_core_error_round_trip():
    err_buf = StringIO()
    w = Writer(stdout=StringIO(), stderr=err_buf, agent_mode=True)
    err = AgentError(
        code=1, error_type="user_error", message="missing flag",
        suggestion="add --env", recoverable=True,
    )
    with pytest.raises(SystemExit) as exc_info:
        w.write_error(err)
    assert exc_info.value.code == 1
    data = json.loads(err_buf.getvalue())
    assert data["status"] == "error"
    assert data["recoverable"] is True


# ── Click end-to-end ──────────────────────────────────────────────────────────

click = pytest.importorskip("click")
from click.testing import CliRunner as ClickRunner
import murli


def test_click_full_flow():
    @click.group()
    def cli():
        pass

    murli.enable(cli)
    murli.annotate(cli, Metadata(
        agent_description="My full-featured CLI",
        mutating=True,
        dry_runnable=True,
        examples=[Example(command="mytool deploy --env prod", description="Deploy to prod")],
    ))

    @cli.command()
    @click.option("--env", required=True)
    @murli.pass_writer
    def deploy(writer, env):
        if writer.is_dry_run():
            writer.write_plan(f"would deploy to {env}", {"env": env})
        else:
            writer.write_success(f"deployed to {env}", {"env": env})

    runner = ClickRunner()

    # Agent + dry-run
    result = runner.invoke(cli, ["--agent", "--dry-run", "deploy", "--env", "prod"])
    data = json.loads(result.output)
    assert data["status"] == "plan"
    assert data["plan"]["env"] == "prod"

    # Agent normal
    result = runner.invoke(cli, ["--agent", "deploy", "--env", "staging"])
    data = json.loads(result.output)
    assert data["status"] == "ok"
    assert data["result"]["env"] == "staging"

    # Schema
    result = runner.invoke(cli, ["--schema"])
    schema = json.loads(result.output)
    assert schema["agent_description"] == "My full-featured CLI"


# ── Argparse end-to-end ───────────────────────────────────────────────────────

def test_argparse_full_flow(capsys):
    parser = argparse.ArgumentParser(prog="mytool", description="My tool")
    murli.enable(parser)
    murli.annotate(parser, Metadata(agent_description="My argparse tool", mutating=True))
    parser.add_argument("--env", default="dev")

    # Normal parse
    args, writer = murli.parse(parser, ["--env", "prod"])
    assert args.env == "prod"
    assert isinstance(writer, Writer)

    # Dry run
    args2, writer2 = murli.parse(parser, ["--dry-run"])
    assert writer2.is_dry_run()

    # Schema
    with pytest.raises(SystemExit):
        murli.parse(parser, ["--schema"])
    data = json.loads(capsys.readouterr().out)
    assert data["name"] == "mytool"
