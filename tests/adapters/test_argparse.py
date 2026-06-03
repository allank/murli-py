import argparse
import json
import sys
import pytest
import murli
import murli.argparse as margparse
from murli._core.writer import Writer
from murli._core.schema import Metadata


def _make_parser(**kwargs) -> argparse.ArgumentParser:
    return argparse.ArgumentParser(**kwargs)


def test_enable_injects_agent_argument():
    parser = _make_parser()
    murli.enable(parser)
    args, writer = murli.parse(parser, [])
    assert hasattr(args, "agent")


def test_parse_returns_namespace_and_writer():
    parser = _make_parser()
    murli.enable(parser)
    result = murli.parse(parser, [])
    assert isinstance(result, tuple)
    assert len(result) == 2
    assert isinstance(result[0], argparse.Namespace)
    assert isinstance(result[1], Writer)


def test_agent_flag_produces_json_writer():
    parser = _make_parser()
    murli.enable(parser)
    args, writer = murli.parse(parser, ["--agent"])
    assert writer.is_tty() is False


def test_dry_run_flag():
    parser = _make_parser()
    murli.enable(parser)
    args, writer = murli.parse(parser, ["--dry-run"])
    assert writer.is_dry_run() is True


def test_force_flag():
    parser = _make_parser()
    murli.enable(parser)
    args, writer = murli.parse(parser, ["--force"])
    assert writer.is_forced() is True


def test_user_args_still_parse():
    parser = _make_parser()
    murli.enable(parser)
    parser.add_argument("--env", default="dev")
    args, writer = murli.parse(parser, ["--env", "prod"])
    assert args.env == "prod"


def test_schema_flag_prints_json_and_exits(capsys):
    parser = _make_parser(prog="mytool", description="A test tool")
    murli.enable(parser)
    with pytest.raises(SystemExit) as exc_info:
        murli.parse(parser, ["--schema"])
    assert exc_info.value.code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["name"] == "mytool"


def test_annotate_sets_metadata():
    parser = _make_parser(prog="mytool")
    murli.enable(parser)
    murli.annotate(parser, Metadata(agent_description="Deploys the app", mutating=True))
    meta = getattr(parser, "_murli_meta", None)
    assert meta is not None
    assert meta.agent_description == "Deploys the app"
    assert meta.mutating is True


def test_build_describe_tree_includes_user_flags():
    parser = _make_parser(prog="mytool", description="My tool")
    murli.enable(parser)
    parser.add_argument("--env", help="Target environment", required=True)
    from murli._adapters.argparse import build_describe_tree
    tree = build_describe_tree(parser)
    assert tree.name == "mytool"
    assert any(f.name == "env" for f in tree.flags)


def test_build_describe_tree_excludes_murli_flags():
    parser = _make_parser(prog="mytool")
    murli.enable(parser)
    from murli._adapters.argparse import build_describe_tree
    tree = build_describe_tree(parser)
    flag_names = [f.name for f in tree.flags]
    for internal in ("agent", "schema", "force", "dry-run", "profile"):
        assert internal not in flag_names


def test_emit_schema_outputs_json(capsys):
    parser = _make_parser(prog="mytool", description="My tool")
    murli.enable(parser)
    parser.add_argument("--env", help="Target env")
    from murli._adapters.argparse import emit_schema
    emit_schema(parser)
    data = json.loads(capsys.readouterr().out)
    assert data["name"] == "mytool"


def test_parse_with_preexisting_subparsers(capsys):
    parser = _make_parser(prog="mytool")
    # Caller adds their own subparsers first
    subparsers = parser.add_subparsers(dest="cmd")
    subparsers.add_parser("deploy")
    murli.enable(parser)  # should find and reuse existing subparsers

    # murli describe subcommand should still work
    with pytest.raises(SystemExit) as exc_info:
        murli.parse(parser, ["describe"])
    assert exc_info.value.code == 0
    data = json.loads(capsys.readouterr().out)
    assert "schema_version" in data


def test_doctor_subcommand_exits_zero(capsys):
    parser = _make_parser(prog="mytool")
    murli.enable(parser)
    with pytest.raises(SystemExit) as exc_info:
        murli.parse(parser, ["doctor"])
    assert exc_info.value.code == 0
    assert "satisfied" in capsys.readouterr().out.lower()


def test_doctor_does_not_falsely_flag_kebab_case_flags(capsys):
    parser = _make_parser(prog="mytool")
    murli.enable(parser)
    parser.add_argument("--dry-run-mode", action="store_true")  # hyphenated, valid
    parser.add_argument("--my-flag", default="x")               # hyphenated, valid
    with pytest.raises(SystemExit) as exc_info:
        murli.parse(parser, ["doctor"])
    assert exc_info.value.code == 0, f"doctor falsely flagged valid kebab-case flags"


def test_build_describe_tree_recurses_into_subparsers():
    """build_describe_tree must include app subcommands in its schema."""
    from murli._adapters.argparse import build_describe_tree

    parser = argparse.ArgumentParser(prog="mytool", description="My tool")
    sub = parser.add_subparsers(dest="command")
    create_sub = sub.add_parser("create", help="Create an item")
    create_sub.add_argument("name", help="Item name")
    create_sub.add_argument("--priority", choices=["low", "high"], help="Priority")

    # Simulate what murli.enable() adds
    sub.add_parser("describe")
    sub.add_parser("doctor")

    tree = build_describe_tree(parser)

    subcommand_names = [s.name for s in tree.subcommands]
    assert "create" in subcommand_names


def test_build_describe_tree_filters_murli_internals():
    """describe/doctor/profile subcommands must not appear in the schema tree."""
    from murli._adapters.argparse import build_describe_tree

    parser = argparse.ArgumentParser(prog="mytool")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("create", help="Create")
    sub.add_parser("describe")
    sub.add_parser("doctor")
    sub.add_parser("profile")

    tree = build_describe_tree(parser)

    subcommand_names = [s.name for s in tree.subcommands]
    assert "describe" not in subcommand_names
    assert "doctor" not in subcommand_names
    assert "profile" not in subcommand_names
    assert "create" in subcommand_names
