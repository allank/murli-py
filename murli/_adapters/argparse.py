from __future__ import annotations
import sys
import json
import argparse
import importlib.metadata
import dataclasses
from typing import Any

from murli._core.writer import Writer, OutputFormat
from murli._core.errors import AgentError
from murli._core.profiles import load_profile_store
from murli._core.schema import (
    DescribeCommandSchema, DescribeOutput,
    FlagSchema, ArgumentMetadata, SafetyBlock, Metadata,
)

_META_ATTR = "_murli_meta"
_MURLI_DESTS = {"agent", "schema", "force", "dry_run", "profile",
                "_murli_subcommand", "_murli_profile_subcommand"}


def _get_tool_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return ""


def enable(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--agent", action="store_true", default=False,
        help="Force JSON output for agent/script use",
    )
    parser.add_argument(
        "--schema", action="store_true", default=False,
        help="Print command schema as JSON and exit",
    )
    parser.add_argument(
        "--force", "--yes", action="store_true", default=False, dest="force",
        help="Skip confirmation prompts",
    )
    parser.add_argument(
        "--dry-run", action="store_true", default=False, dest="dry_run",
        help="Simulate without making changes",
    )
    parser.add_argument(
        "--profile", default=None, metavar="NAME",
        help="Load a named flag profile",
    )
    _mount_murli_subcommands(parser)


def _mount_murli_subcommands(parser: argparse.ArgumentParser) -> None:
    subparsers_action = None
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            subparsers_action = action
            break

    if subparsers_action is None:
        subparsers_action = parser.add_subparsers(dest="_murli_subcommand")

    # Record which dest to read murli subcommands from
    parser._murli_subcommand_dest = subparsers_action.dest

    subparsers_action.add_parser("describe", help="Print full command schema as JSON")
    subparsers_action.add_parser("doctor", help="Check naming conventions")

    profile_parser = subparsers_action.add_parser("profile", help="Manage named flag profiles")
    profile_sub = profile_parser.add_subparsers(dest="_murli_profile_subcommand")
    profile_sub.add_parser("list", help="List profiles")
    _ps = profile_sub.add_parser("set", help="Save a profile (KEY=VALUE pairs)")
    _ps.add_argument("name")
    _ps.add_argument("flags", nargs="*")
    _pd = profile_sub.add_parser("delete", help="Delete a profile")
    _pd.add_argument("name")
    _psd = profile_sub.add_parser("set-default", help="Set the default profile")
    _psd.add_argument("name")
    _psh = profile_sub.add_parser("show", help="Show a profile")
    _psh.add_argument("name")


def parse(
    parser: argparse.ArgumentParser,
    args: list[str] | None = None,
) -> tuple[argparse.Namespace, Writer]:
    if args is None:
        args = sys.argv[1:]

    # Quick pre-parse for --schema (eager, exit immediately)
    pre, _ = parser.parse_known_args(args)
    if getattr(pre, "schema", False):
        emit_schema(parser)
        sys.exit(0)

    # Apply profile defaults if --profile given
    if getattr(pre, "profile", None):
        tool_name = parser.prog or "app"
        store = load_profile_store(tool_name)
        profile = store.get(pre.profile)
        if profile is None:
            parser.error(f"Profile '{pre.profile}' not found.")
        parser.set_defaults(**{k.lstrip("-").replace("-", "_"): v
                               for k, v in profile.flags.items()})

    namespace = parser.parse_args(args)

    # Handle murli built-in subcommands
    murli_dest = getattr(parser, "_murli_subcommand_dest", "_murli_subcommand")
    subcommand = getattr(namespace, murli_dest, None)
    if subcommand == "describe":
        _handle_describe(parser)
        sys.exit(0)
    if subcommand == "doctor":
        _handle_doctor(parser)
    if subcommand == "profile":
        _handle_profile(parser, namespace)

    writer = Writer(
        agent_mode=getattr(namespace, "agent", False),
        force=getattr(namespace, "force", False),
        dry_run=getattr(namespace, "dry_run", False),
        tool_version=_get_tool_version(parser.prog or ""),
    )
    return namespace, writer


def _handle_describe(parser: argparse.ArgumentParser) -> None:
    def _clean(d: Any) -> Any:
        if isinstance(d, dict):
            return {k: _clean(v) for k, v in d.items() if v is not None and v != [] and v != {}}
        if isinstance(d, list):
            return [_clean(i) for i in d]
        return d

    tool_name = parser.prog or "unknown"
    tree = build_describe_tree(parser)
    output = DescribeOutput(
        name=tool_name,
        summary=parser.description or "",
        schema_version="1.0",
        tool_version=_get_tool_version(tool_name),
        capabilities=["agent", "schema", "dry-run", "force", "profiles"],
        commands=tree.subcommands,
    )
    print(json.dumps(_clean(dataclasses.asdict(output)), indent=2))


def _handle_doctor(parser: argparse.ArgumentParser) -> None:
    from murli._core.schema import check_conventions
    flag_names = [
        next((s.lstrip("-") for s in a.option_strings if s.startswith("--")), a.dest)
        for a in parser._actions
        if a.dest not in _MURLI_DESTS
        and not isinstance(a, (argparse._HelpAction, argparse._SubParsersAction))
        and a.option_strings
    ]
    issues = check_conventions([], flag_names, sys.stdout)
    if issues == 0:
        print("All naming conventions satisfied.")
        sys.exit(0)
    else:
        print(f"{issues} issue(s) found.")
        sys.exit(1)


def _handle_profile(parser: argparse.ArgumentParser, namespace: argparse.Namespace) -> None:
    tool_name = parser.prog or "app"
    sub = getattr(namespace, "_murli_profile_subcommand", None)

    if sub == "list" or sub is None:
        store = load_profile_store(tool_name)
        if not store.names():
            print("No profiles saved.")
        for name in store.names():
            suffix = " (default)" if name == store.default else ""
            print(f"{name}{suffix}")
        sys.exit(0)

    if sub == "set":
        store = load_profile_store(tool_name)
        flag_dict: dict[str, str] = {}
        for flag in getattr(namespace, "flags", []):
            if "=" in flag:
                k, v = flag.split("=", 1)
                flag_dict[k.lstrip("-")] = v
        from murli._core.profiles import Profile
        store.set(namespace.name, Profile(flags=flag_dict))
        store.save(tool_name)
        print(f"Profile '{namespace.name}' saved.")
        sys.exit(0)

    if sub == "delete":
        store = load_profile_store(tool_name)
        store.delete(namespace.name)
        store.save(tool_name)
        print(f"Profile '{namespace.name}' deleted.")
        sys.exit(0)

    if sub == "set-default":
        store = load_profile_store(tool_name)
        try:
            store.set_default(namespace.name)
        except KeyError:
            parser.error(f"Profile '{namespace.name}' not found.")
        store.save(tool_name)
        print(f"Profile '{namespace.name}' set as default.")
        sys.exit(0)

    if sub == "show":
        store = load_profile_store(tool_name)
        profile = store.get(namespace.name)
        if profile is None:
            print(f"Profile '{namespace.name}' not found.", file=sys.stderr)
            sys.exit(1)
        print(json.dumps({"name": namespace.name, "flags": profile.flags}, indent=2))
        sys.exit(0)


def annotate(parser: argparse.ArgumentParser, meta: Metadata) -> None:
    setattr(parser, _META_ATTR, meta)


def build_describe_tree(parser: argparse.ArgumentParser) -> DescribeCommandSchema:
    meta: Metadata | None = getattr(parser, _META_ATTR, None)
    flags = []
    arguments = []
    subcommands = []

    for action in parser._actions:
        if isinstance(action, argparse._HelpAction):
            continue
        if action.dest in _MURLI_DESTS:
            continue
        if isinstance(action, argparse._SubParsersAction):
            for sub_name, sub_parser in action.choices.items():
                if sub_name not in ("describe", "doctor", "profile"):
                    sub_tree = build_describe_tree(sub_parser)
                    subcommands.append(dataclasses.replace(sub_tree, name=sub_name))
            continue
        if action.option_strings:
            long_names = [s for s in action.option_strings if s.startswith("--")]
            name = (long_names[0].lstrip("-") if long_names
                    else action.option_strings[0].lstrip("-"))
            flags.append(FlagSchema(
                name=name,
                description=action.help or "",
                type="bool" if isinstance(action, argparse._StoreTrueAction) else "string",
                required=getattr(action, "required", False),
                default=str(action.default) if action.default not in (None, argparse.SUPPRESS) else "",
            ))
        else:
            arguments.append(ArgumentMetadata(
                name=action.dest,
                description=action.help or "",
                required=action.nargs not in ("?", "*"),
            ))

    safety = None
    if meta:
        safety = SafetyBlock(
            read_only=not meta.mutating,
            idempotent=meta.idempotent,
            destructive=meta.destructive,
            dry_run_supported=meta.dry_runnable,
        )

    return DescribeCommandSchema(
        name=parser.prog or "",
        summary=parser.description or "",
        agent_description=meta.agent_description if meta else "",
        when_to_use=meta.when_to_use if meta else "",
        idempotent=meta.idempotent if meta else False,
        mutating=meta.mutating if meta else False,
        arguments=arguments,
        flags=flags,
        returns=meta.returns if meta else None,
        examples=list(meta.examples) if meta else [],
        subcommands=subcommands,
        safety=safety,
    )


def emit_schema(parser: argparse.ArgumentParser) -> None:
    def _clean(d: Any) -> Any:
        if isinstance(d, dict):
            return {k: _clean(v) for k, v in d.items() if v is not None and v != [] and v != {}}
        if isinstance(d, list):
            return [_clean(i) for i in d]
        return d

    schema = build_describe_tree(parser)
    print(json.dumps(_clean(dataclasses.asdict(schema)), indent=2))
