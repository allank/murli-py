import json
import pytest

click = pytest.importorskip("click")
from click.testing import CliRunner
import murli
from murli._core.writer import Writer, OutputFormat


def _make_cli():
    @click.group()
    def cli():
        pass
    return cli


def test_enable_injects_agent_flag():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "--agent" in result.output


def test_enable_injects_force_flag():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "--force" in result.output


def test_enable_injects_dry_run_flag():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "--dry-run" in result.output


def test_enable_injects_profile_flag():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    assert "--profile" in result.output


def test_pass_writer_injects_writer_instance():
    cli = _make_cli()
    murli.enable(cli)
    captured = []

    @cli.command()
    @murli.pass_writer
    def greet(writer):
        captured.append(writer)

    runner = CliRunner()
    runner.invoke(cli, ["greet"])
    assert len(captured) == 1
    assert isinstance(captured[0], Writer)


def test_agent_flag_produces_json_envelope():
    cli = _make_cli()
    murli.enable(cli)

    @cli.command()
    @murli.pass_writer
    def deploy(writer):
        writer.write_success("deployed", {"env": "prod"})

    runner = CliRunner()
    result = runner.invoke(cli, ["--agent", "deploy"])
    data = json.loads(result.output)
    assert data["status"] == "ok"
    assert data["result"] == {"env": "prod"}


def test_dry_run_flag_reaches_writer():
    cli = _make_cli()
    murli.enable(cli)
    captured = []

    @cli.command()
    @murli.pass_writer
    def deploy(writer):
        captured.append(writer.is_dry_run())

    runner = CliRunner()
    runner.invoke(cli, ["--dry-run", "deploy"])
    assert captured[0] is True


def test_force_flag_reaches_writer():
    cli = _make_cli()
    murli.enable(cli)
    captured = []

    @cli.command()
    @murli.pass_writer
    def deploy(writer):
        captured.append(writer.is_forced())

    runner = CliRunner()
    runner.invoke(cli, ["--force", "deploy"])
    assert captured[0] is True


def test_get_writer_returns_writer():
    cli = _make_cli()
    murli.enable(cli)
    captured = []

    @cli.command()
    @click.pass_context
    def greet(ctx):
        captured.append(murli.get_writer(ctx))

    runner = CliRunner()
    runner.invoke(cli, ["greet"])
    assert isinstance(captured[0], Writer)


# Task 13 tests

from murli._core.schema import Metadata, Example


def test_schema_flag_exits_zero_and_outputs_json():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--schema"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "name" in data
    assert "flags" in data


def test_annotate_sets_agent_description():
    cli = _make_cli()
    murli.enable(cli)
    murli.annotate(cli, Metadata(agent_description="Deploys the app", mutating=True))
    runner = CliRunner()
    result = runner.invoke(cli, ["--schema"])
    data = json.loads(result.output)
    assert data["agent_description"] == "Deploys the app"
    assert data["mutating"] is True


def test_build_describe_tree_includes_subcommands():
    cli = _make_cli()
    murli.enable(cli)

    @cli.command()
    @click.option("--env", required=True, help="Target environment")
    @murli.pass_writer
    def deploy(writer, env):
        pass

    from murli._adapters.click import build_describe_tree
    tree = build_describe_tree(cli)
    user_cmds = [c for c in tree.subcommands if c.name not in ("describe", "doctor", "profile")]
    assert any(c.name == "deploy" for c in user_cmds)
    deploy_schema = next(c for c in user_cmds if c.name == "deploy")
    assert any(f.name == "env" for f in deploy_schema.flags)


def test_schema_excludes_murli_internal_flags():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["--schema"])
    data = json.loads(result.output)
    flag_names = [f["name"] for f in data.get("flags", [])]
    for internal in ("agent", "schema", "force", "dry-run", "profile"):
        assert internal not in flag_names, f"Internal flag '{internal}' leaked into schema"


# Task 14 tests

def test_describe_subcommand_outputs_full_tree():
    cli = _make_cli()
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["describe"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert "name" in data
    assert "schema_version" in data
    assert "commands" in data


def test_doctor_subcommand_reports_ok():
    cli = _make_cli()
    murli.enable(cli)

    @cli.command("my-cmd")
    @murli.pass_writer
    def my_cmd(writer):
        pass

    runner = CliRunner()
    result = runner.invoke(cli, ["doctor"])
    assert result.exit_code == 0
    assert "satisfied" in result.output.lower() or "0" in result.output


def test_profile_list_subcommand(tmp_profile_dir):
    cli = _make_cli()
    cli.name = "mytool"
    murli.enable(cli)
    runner = CliRunner()
    result = runner.invoke(cli, ["profile", "list"])
    assert result.exit_code == 0


def test_profile_set_and_list(tmp_profile_dir):
    cli = _make_cli()
    cli.name = "mytool"
    murli.enable(cli)
    runner = CliRunner()
    runner.invoke(cli, ["profile", "set", "prod", "env=production"])
    result = runner.invoke(cli, ["profile", "list"])
    assert "prod" in result.output


def test_profile_show(tmp_profile_dir):
    cli = _make_cli()
    cli.name = "mytool"
    murli.enable(cli)
    runner = CliRunner()
    runner.invoke(cli, ["profile", "set", "prod", "env=production"])
    result = runner.invoke(cli, ["profile", "show", "prod"])
    assert result.exit_code == 0
    data = json.loads(result.output)
    assert data["flags"]["env"] == "production"


def test_profile_set_default(tmp_profile_dir):
    cli = _make_cli()
    cli.name = "mytool"
    murli.enable(cli)
    runner = CliRunner()
    runner.invoke(cli, ["profile", "set", "prod", "env=production"])
    result = runner.invoke(cli, ["profile", "set-default", "prod"])
    assert result.exit_code == 0
    result = runner.invoke(cli, ["profile", "list"])
    assert "default" in result.output.lower() or "prod" in result.output


def test_profile_delete(tmp_profile_dir):
    cli = _make_cli()
    cli.name = "mytool"
    murli.enable(cli)
    runner = CliRunner()
    runner.invoke(cli, ["profile", "set", "prod", "env=production"])
    runner.invoke(cli, ["profile", "delete", "prod"])
    result = runner.invoke(cli, ["profile", "list"])
    assert "prod" not in result.output


def test_enable_is_idempotent():
    cli = _make_cli()
    murli.enable(cli)
    murli.enable(cli)  # second call should be a no-op
    runner = CliRunner()
    result = runner.invoke(cli, ["--help"])
    # --agent should appear exactly once
    assert result.output.count("--agent") == 1


def test_enable_skips_output_injection_when_subcommand_defines_it():
    """murli must not inject --output when any subcommand already uses that name."""
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--output", "-o", type=click.Choice(["table", "csv"]), default="table")
    def items(output):
        click.echo(output)

    murli.enable(cli)

    param_names = [p.name for p in cli.params]
    assert "output" not in param_names
    assert "agent" in param_names
    assert "force" in param_names


def test_enable_injects_output_when_no_collision():
    """murli injects --output when no subcommand defines it."""
    @click.group()
    def cli():
        pass

    @cli.command()
    @murli.pass_writer
    def deploy(writer):
        writer.write_success("ok", {})

    murli.enable(cli)

    param_names = [p.name for p in cli.params]
    assert "output" in param_names
