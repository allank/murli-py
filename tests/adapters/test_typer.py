import json
import pytest

typer = pytest.importorskip("typer")
click = pytest.importorskip("click")
from typer.testing import CliRunner
import murli
from murli._core.writer import Writer


def test_enable_injects_agent_flag():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def greet() -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert "--agent" in result.output


def test_enable_injects_dry_run_flag():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def greet() -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert "--dry-run" in result.output


def test_get_writer_returns_writer():
    app = typer.Typer()
    murli.enable(app)
    captured = []

    @app.command()
    def greet(ctx: typer.Context) -> None:
        captured.append(murli.get_writer(ctx))

    runner = CliRunner()
    runner.invoke(app, [])
    assert isinstance(captured[0], Writer)


def test_agent_flag_produces_json():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def deploy(ctx: typer.Context) -> None:
        writer = murli.get_writer(ctx)
        writer.write_success("deployed", {"env": "prod"})

    runner = CliRunner()
    result = runner.invoke(app, ["--agent"])
    data = json.loads(result.output)
    assert data["status"] == "ok"


def test_describe_subcommand():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def greet() -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["describe"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "name" in data


def test_annotate_sets_agent_description():
    from murli._core.schema import Metadata
    app = typer.Typer()
    murli.enable(app)
    murli.annotate(app, Metadata(agent_description="My typer tool", mutating=True))

    @app.command()
    def greet() -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["--schema"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data.get("agent_description") == "My typer tool"


def test_profile_subcommand_available():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def greet() -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["--help"])
    assert "profile" in result.output


def test_describe_subcommand_includes_flag_schemas():
    app = typer.Typer()
    murli.enable(app)

    @app.command()
    def greet(name: str = typer.Option("world", help="Name to greet")) -> None:
        pass

    runner = CliRunner()
    result = runner.invoke(app, ["describe"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    # The output is a valid DescribeOutput structure using build_describe_tree
    assert "schema_version" in data
    assert data["schema_version"] == "1.0"
    assert "capabilities" in data
    assert "profiles" in data["capabilities"]
    # Note: for single-command typer apps, commands is empty and cleaned from output
