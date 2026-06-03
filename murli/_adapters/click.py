from __future__ import annotations
import sys
import json
import dataclasses
import functools
import importlib.metadata
from typing import Any

import click

from murli._core.writer import Writer, OutputFormat, VALID_OUTPUT_FORMATS
from murli._core.errors import AgentError, EXIT_USER_ERROR
from murli._core.profiles import load_profile_store, Profile
from murli._core.schema import (
    DescribeCommandSchema, DescribeOutput, FlagSchema,
    ArgumentMetadata, SafetyBlock, Metadata, apply_flag_annotation,
    format_agents_md,
)

_WRITER_KEY = "_murli_writer"
_META_ATTR = "_murli_meta"
_MURLI_FLAGS = {"agent", "schema", "force", "dry_run", "profile", "output"}


def _get_tool_version(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return ""


def _schema_callback(ctx: click.Context, param: click.Parameter, value: bool) -> None:
    if not value or ctx.resilient_parsing:
        return
    emit_schema(ctx.command)
    ctx.exit(0)


def _has_output_option(cmd: click.BaseCommand) -> bool:
    """Return True if cmd or any of its subcommands defines an --output option."""
    for param in cmd.params:
        if isinstance(param, click.Option) and param.name == "output":
            return True
    if isinstance(cmd, click.Group):
        for sub in cmd.commands.values():
            if _has_output_option(sub):
                return True
    return False


def _add_standard_options(group: click.BaseCommand) -> None:
    group.params.append(click.Option(
        ["--agent"], is_flag=True, default=False,
        expose_value=True,
        help="Force JSON output for agent/script use",
    ))
    group.params.append(click.Option(
        ["--schema"], is_flag=True, default=False,
        is_eager=True, expose_value=True,
        callback=_schema_callback,
        help="Print command schema as JSON and exit",
    ))
    group.params.append(click.Option(
        ["--force", "--yes"], is_flag=True, default=False,
        expose_value=True,
        help="Skip confirmation prompts",
    ))
    group.params.append(click.Option(
        ["--dry-run"], is_flag=True, default=False,
        expose_value=True,
        help="Simulate without making changes",
    ))
    group.params.append(click.Option(
        ["--profile"], default=None, metavar="NAME",
        expose_value=True,
        help="Load a named flag profile",
    ))
    if not _has_output_option(group):
        group.params.append(click.Option(
            ["--output"], default=None, metavar="FORMAT",
            expose_value=True,
            help="Output format: json | ndjson | text",
        ))

    original_callback = group.callback
    if original_callback is not None:
        @functools.wraps(original_callback)
        def _callback_wrapper(*args: Any, **kwargs: Any) -> Any:
            for key in _MURLI_FLAGS:
                kwargs.pop(key, None)
            return original_callback(*args, **kwargs)
        group.callback = _callback_wrapper


def _resolve_output_format(raw: str | None) -> OutputFormat | None:
    if raw is None:
        return None
    return {"json": OutputFormat.JSON, "ndjson": OutputFormat.NDJSON, "text": OutputFormat.TEXT}.get(raw)


def _make_writer(ctx: click.Context) -> Writer:
    p = ctx.params
    raw_output = p.get("output")
    fmt = _resolve_output_format(raw_output)
    return Writer(
        agent_mode=p.get("agent", False),
        force=p.get("force", False),
        dry_run=p.get("dry_run", False),
        output_format=fmt,
        tool_version=_get_tool_version(ctx.info_name or ""),
    )


def _apply_profile(ctx: click.Context, profile_name: str) -> None:
    tool_name = ctx.info_name or "app"
    store = load_profile_store(tool_name)
    profile = store.get(profile_name)
    if profile is None:
        raise click.UsageError(
            f"Profile '{profile_name}' not found. Run '{tool_name} profile list' to see available profiles."
        )
    for key, value in profile.flags.items():
        param_name = key.lstrip("-").replace("-", "_")
        if param_name in ctx.params:
            ctx.params[param_name] = value


def enable(group: click.BaseCommand) -> None:
    if getattr(group, "_murli_enabled", False):
        return
    group._murli_enabled = True

    _add_standard_options(group)

    original_invoke = group.invoke

    def _murli_invoke(ctx: click.Context) -> Any:
        # Validate --output early so we can report errors properly
        raw_output = ctx.params.get("output")
        if raw_output is not None and raw_output not in VALID_OUTPUT_FORMATS:
            w = Writer(agent_mode=ctx.params.get("agent", False))
            w.write_error(AgentError(
                code=EXIT_USER_ERROR, error_type="invalid_output_format",
                message=f"unknown --output value '{raw_output}'",
                suggestion="Use --output json, ndjson, or text",
                recoverable=True,
                valid_values=VALID_OUTPUT_FORMATS,
            ))

        profile_name = ctx.params.get("profile")
        if profile_name:
            _apply_profile(ctx, profile_name)

        writer = _make_writer(ctx)
        ctx.ensure_object(dict)
        ctx.obj[_WRITER_KEY] = writer

        # Mutation guard: reject mutating leaf commands in non-TTY mode without --force.
        # --dry-run is exempt (preview-only). Groups are excluded — they are routers;
        # the guard belongs on individual subcommands, not the dispatcher.
        meta: Metadata | None = getattr(group, _META_ATTR, None)
        if (meta and meta.mutating and not isinstance(group, click.Group)
                and not writer.is_tty() and not writer.is_forced() and not writer.is_dry_run()):
            writer.write_error(AgentError(
                code=EXIT_USER_ERROR, error_type="confirmation_required",
                message="This command mutates state and requires explicit confirmation.",
                suggestion="Pass --force or --yes to proceed without a TTY.",
                recoverable=True,
            ))

        return original_invoke(ctx)

    group.invoke = _murli_invoke

    if isinstance(group, click.Group):
        group.add_command(_build_describe_command(group), "describe")
        group.add_command(_build_doctor_command(group), "doctor")
        group.add_command(_build_profile_command(), "profile")


def new_writer(ctx: click.Context) -> Writer:
    ctx.ensure_object(dict)
    writer = ctx.obj.get(_WRITER_KEY)
    if writer is None:
        writer = _make_writer(ctx)
        ctx.obj[_WRITER_KEY] = writer
    return writer


def get_writer(ctx: click.Context) -> Writer:
    return new_writer(ctx)


def pass_writer(f):  # noqa: ANN001
    @functools.wraps(f)
    @click.pass_context
    def wrapper(ctx: click.Context, *args: Any, **kwargs: Any) -> Any:
        writer = new_writer(ctx)
        return ctx.invoke(f, writer, *args, **kwargs)
    return wrapper


def annotate(cmd: click.BaseCommand, meta: Metadata) -> None:
    setattr(cmd, _META_ATTR, meta)


def _click_type_name(t: click.ParamType) -> str:
    name = t.name.lower() if hasattr(t, "name") else "string"
    return {"integer": "int", "float": "float", "boolean": "bool", "path": "path"}.get(name, "string")


def build_describe_tree(cmd: click.BaseCommand) -> DescribeCommandSchema:
    meta: Metadata | None = getattr(cmd, _META_ATTR, None)

    flags = []
    arguments = []
    for param in cmd.params:
        if isinstance(param, click.Option):
            if param.name in _MURLI_FLAGS:
                continue
            fs = FlagSchema(
                name=(param.name or "").replace("_", "-"),
                description=param.help or "",
                type=_click_type_name(param.type),
                required=param.required,
                default=str(param.default) if param.default not in (None, False, True) else "",
            )
            if meta and param.name and param.name.replace("_", "-") in (meta.flag_annotations or {}):
                ann = meta.flag_annotations[param.name.replace("_", "-")]
                apply_flag_annotation(fs, ann)
            flags.append(fs)
        elif isinstance(param, click.Argument):
            arguments.append(ArgumentMetadata(
                name=param.name or "",
                required=param.required,
                type=_click_type_name(param.type),
            ))

    subcommands = []
    if isinstance(cmd, click.Group):
        for sub in cmd.commands.values():
            if sub.name not in ("describe", "doctor", "profile"):
                subcommands.append(build_describe_tree(sub))

    safety = None
    if meta:
        safety = SafetyBlock(
            read_only=not meta.mutating,
            idempotent=meta.idempotent,
            destructive=meta.destructive,
            dry_run_supported=meta.dry_runnable,
        )

    return DescribeCommandSchema(
        name=cmd.name or "",
        summary=cmd.help or "",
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


def emit_schema(cmd: click.BaseCommand) -> None:
    def _clean(d: Any) -> Any:
        if isinstance(d, dict):
            return {k: _clean(v) for k, v in d.items() if v is not None and v != {}}
        if isinstance(d, list):
            return [_clean(i) for i in d]
        return d

    schema = build_describe_tree(cmd)
    print(json.dumps(_clean(dataclasses.asdict(schema)), indent=2))


def _build_describe_command(root: click.BaseCommand) -> click.Command:
    @click.command("describe", help="Print the full command schema as JSON")
    @click.option("--agents-md", is_flag=True, default=False,
                  help="Generate an AGENTS.md stub instead of JSON")
    @click.pass_context
    def describe(ctx: click.Context, agents_md: bool) -> None:
        def _clean(d: Any) -> Any:
            if isinstance(d, dict):
                return {k: _clean(v) for k, v in d.items() if v is not None and v != {}}
            if isinstance(d, list):
                return [_clean(i) for i in d]
            return d

        tool_name = root.name or "unknown"
        version = _get_tool_version(tool_name)

        commands = []
        if isinstance(root, click.Group):
            for sub in root.commands.values():
                if sub.name not in ("describe", "doctor", "profile"):
                    commands.append(build_describe_tree(sub))

        output = DescribeOutput(
            name=tool_name,
            summary=root.help or "",
            schema_version="1.0",
            tool_version=version,
            capabilities=["agent", "schema", "dry-run", "force", "profiles"],
            commands=commands,
        )

        if agents_md:
            click.echo(format_agents_md(output))
        else:
            click.echo(json.dumps(_clean(dataclasses.asdict(output)), indent=2))

    return describe


def _build_doctor_command(root: click.BaseCommand) -> click.Command:
    @click.command("doctor", help="Check command and flag naming conventions")
    @click.pass_context
    def doctor(ctx: click.Context) -> None:
        from murli._core.schema import check_conventions

        command_names: list[str] = []
        flag_names: list[str] = []

        if isinstance(root, click.Group):
            command_names = [n for n in root.commands if n not in ("describe", "doctor", "profile")]

        for param in root.params:
            if isinstance(param, click.Option) and param.name not in _MURLI_FLAGS:
                flag_names.append(param.name or "")

        issues = check_conventions(command_names, flag_names, sys.stdout)
        if issues == 0:
            click.echo("All naming conventions satisfied.")
        else:
            click.echo(f"{issues} issue(s) found.")
            sys.exit(1)

    return doctor


def _build_profile_command() -> click.Group:
    @click.group("profile", help="Manage named flag profiles")
    def profile_group() -> None:
        pass

    @profile_group.command("list", help="List all profiles")
    @click.pass_context
    def profile_list(ctx: click.Context) -> None:
        tool_name = ctx.find_root().info_name or "app"
        store = load_profile_store(tool_name)
        if not store.names():
            click.echo("No profiles saved.")
            return
        for name in store.names():
            suffix = " (default)" if name == store.default else ""
            click.echo(f"{name}{suffix}")

    @profile_group.command("set", help="Save a profile (KEY=VALUE pairs)")
    @click.argument("name")
    @click.argument("flags", nargs=-1)
    @click.pass_context
    def profile_set(ctx: click.Context, name: str, flags: tuple[str, ...]) -> None:
        tool_name = ctx.find_root().info_name or "app"
        store = load_profile_store(tool_name)
        flag_dict: dict[str, str] = {}
        for flag in flags:
            if "=" in flag:
                k, v = flag.split("=", 1)
                flag_dict[k.lstrip("-")] = v
        store.set(name, Profile(flags=flag_dict))
        store.save(tool_name)
        click.echo(f"Profile '{name}' saved.")

    @profile_group.command("delete", help="Delete a profile")
    @click.argument("name")
    @click.pass_context
    def profile_delete(ctx: click.Context, name: str) -> None:
        tool_name = ctx.find_root().info_name or "app"
        store = load_profile_store(tool_name)
        store.delete(name)
        store.save(tool_name)
        click.echo(f"Profile '{name}' deleted.")

    @profile_group.command("set-default", help="Set the default profile")
    @click.argument("name")
    @click.pass_context
    def profile_set_default(ctx: click.Context, name: str) -> None:
        tool_name = ctx.find_root().info_name or "app"
        store = load_profile_store(tool_name)
        try:
            store.set_default(name)
        except KeyError:
            raise click.UsageError(f"Profile '{name}' not found.")
        store.save(tool_name)
        click.echo(f"Profile '{name}' set as default.")

    @profile_group.command("show", help="Show a profile's stored flags")
    @click.argument("name")
    @click.pass_context
    def profile_show(ctx: click.Context, name: str) -> None:
        tool_name = ctx.find_root().info_name or "app"
        store = load_profile_store(tool_name)
        profile = store.get(name)
        if profile is None:
            raise click.UsageError(f"Profile '{name}' not found.")
        click.echo(json.dumps({"name": name, "flags": profile.flags}, indent=2))

    return profile_group
