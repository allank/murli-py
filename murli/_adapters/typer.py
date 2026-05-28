"""Typer adapter for murli.

Strategy: patch ``typer.main.get_command`` (and ``typer.testing._get_command``)
at the module level so that, whenever the click command is built for a
murli-enabled Typer app, we inject the murli options + subcommands into it.
This ensures the injection works regardless of whether the app is invoked
directly (``app.__call__``) or via ``typer.testing.CliRunner``.

For single-command apps (TyperCommand):
  - Inject options directly onto the TyperCommand.
  - Enable ``allow_extra_args`` so that the special "describe"/"doctor" tokens
    can be caught in the wrapped invoke without being rejected as unknown args.

For multi-command apps (TyperGroup):
  - Inject options onto the TyperGroup.
  - Add describe/doctor as real click subcommands via ``add_command``.
"""
from __future__ import annotations

import json
from typing import Any

from murli._core.writer import Writer
from murli._core.schema import Metadata

_WRITER_KEY = "_murli_writer"
_MURLI_FLAGS = {"agent", "dry_run", "force", "schema", "profile"}

# Set of id()s of Typer instances that have been murli-enabled.
_enabled_ids: set[int] = set()

# Whether we have already patched typer.main.get_command.
_patched = False


def _patch_typer_get_command() -> None:
    """Monkey-patch ``typer.main.get_command`` (and ``typer.testing._get_command``)
    to wrap the returned click command with murli options/subcommands when the
    Typer instance has been registered with ``enable()``.
    """
    global _patched
    if _patched:
        return
    _patched = True

    import typer.main as _tm

    _original = _tm.get_command

    def _wrapped(typer_instance: Any) -> Any:
        cmd = _original(typer_instance)
        if id(typer_instance) in _enabled_ids:
            _inject(cmd)
            # Transfer any _murli_meta stored on the Typer app to the click command.
            if not hasattr(cmd, "_murli_meta") and hasattr(typer_instance, "_murli_meta"):
                from murli._adapters.click import annotate as click_annotate
                click_annotate(cmd, typer_instance._murli_meta)
        return cmd

    _tm.get_command = _wrapped

    # typer.testing imports get_command at module load time as ``_get_command``.
    # We must patch that reference too so the CliRunner picks up the injection.
    try:
        import typer.testing as _tt
        _tt._get_command = _wrapped
    except ImportError:
        pass


def _inject(cmd: Any) -> None:
    """Inject murli options and subcommands into a freshly-built TyperGroup/TyperCommand."""
    import typer.core as _tc

    is_group = hasattr(cmd, "add_command")

    # ------------------------------------------------------------------
    # 1. Add standard murli options to the command
    # ------------------------------------------------------------------
    option_defs = [
        dict(param_decls=["--agent"],          is_flag=True, default=False,
             help="Force JSON output for agent/script use"),
        dict(param_decls=["--schema"],         is_flag=True, default=False,
             help="Print command schema as JSON and exit", is_eager=True),
        dict(param_decls=["--force", "--yes"], is_flag=True, default=False,
             help="Skip confirmation prompts"),
        dict(param_decls=["--dry-run"],        is_flag=True, default=False,
             help="Simulate without making changes"),
        dict(param_decls=["--profile"],        default=None, metavar="NAME",
             help="Load a named flag profile"),
    ]
    for opt_def in option_defs:
        cmd.params.append(_tc.TyperOption(**opt_def))

    # ------------------------------------------------------------------
    # 2. For TyperGroup: add describe/doctor as real click subcommands.
    #    For TyperCommand: enable allow_extra_args so we can intercept
    #    "describe"/"doctor" tokens ourselves.
    # ------------------------------------------------------------------
    if is_group:
        cmd.add_command(_build_describe_command(cmd), "describe")
        cmd.add_command(_build_doctor_command(cmd), "doctor")
        from murli._adapters.click import _build_profile_command
        cmd.add_command(_build_profile_command(), "profile")
    else:
        cmd.allow_extra_args = True
        cmd.allow_interspersed_args = False

    # ------------------------------------------------------------------
    # 3. Wrap cmd.invoke to create a Writer before the real invoke runs
    # ------------------------------------------------------------------
    original_invoke = cmd.invoke

    def _murli_invoke(ctx: Any) -> Any:
        # In single-command mode, intercept special subcommand-like tokens.
        if not is_group and ctx.args:
            first = ctx.args[0]
            if first == "describe":
                _run_describe(cmd, ctx)
                return None
            if first == "doctor":
                _run_doctor(cmd, ctx)
                return None

        # Extract and strip murli flags so they don't reach user callbacks.
        agent    = ctx.params.pop("agent",    False)
        _schema  = ctx.params.pop("schema",   False)
        force    = ctx.params.pop("force",    False)
        dry_run  = ctx.params.pop("dry_run",  False)
        _profile = ctx.params.pop("profile",  None)

        if _schema:
            from murli._adapters.click import emit_schema
            emit_schema(cmd)
            ctx.exit(0)
            return None

        writer = Writer(agent_mode=agent, force=force, dry_run=dry_run)
        ctx.ensure_object(dict)
        ctx.obj[_WRITER_KEY] = writer
        return original_invoke(ctx)

    cmd.invoke = _murli_invoke


# ---------------------------------------------------------------------------
# Describe / doctor helpers
# ---------------------------------------------------------------------------

def _run_describe(cmd: Any, ctx: Any) -> None:
    """Print the command schema to stdout."""
    import dataclasses
    from murli._adapters.click import build_describe_tree, _get_tool_version
    from murli._core.schema import DescribeOutput

    def _clean(d: Any) -> Any:
        if isinstance(d, dict):
            return {k: _clean(v) for k, v in d.items() if v is not None and v != [] and v != {}}
        if isinstance(d, list):
            return [_clean(i) for i in d]
        return d

    tool_name = getattr(cmd, "name", None) or "unknown"
    version = _get_tool_version(tool_name)

    commands = []
    if hasattr(cmd, "commands"):
        for sub in cmd.commands.values():
            if sub.name not in ("describe", "doctor", "profile"):
                commands.append(build_describe_tree(sub))

    output = DescribeOutput(
        name=tool_name,
        summary=getattr(cmd, "help", "") or "",
        schema_version="1.0",
        tool_version=version,
        capabilities=["agent", "schema", "dry-run", "force", "profiles"],
        commands=commands,
    )
    print(json.dumps(_clean(dataclasses.asdict(output)), indent=2))


def _run_doctor(cmd: Any, ctx: Any) -> None:
    """Check naming conventions."""
    import sys
    from murli._core.schema import check_conventions

    command_names: list[str] = []
    if hasattr(cmd, "commands"):
        command_names = [
            n for n in cmd.commands
            if n not in ("describe", "doctor", "profile")
        ]
    issues = check_conventions(command_names, [], sys.stdout)
    if issues == 0:
        print("All naming conventions satisfied.")
    else:
        print(f"{issues} issue(s) found.")
        sys.exit(1)


def _build_describe_command(root: Any) -> Any:
    """Build a click ``describe`` subcommand for TyperGroup apps."""
    import click

    @click.command("describe", help="Print the full command schema as JSON")
    @click.pass_context
    def describe(ctx: Any) -> None:
        _run_describe(root, ctx)

    return describe


def _build_doctor_command(root: Any) -> Any:
    """Build a click ``doctor`` subcommand for TyperGroup apps."""
    import click

    @click.command("doctor", help="Check command and flag naming conventions")
    @click.pass_context
    def doctor(ctx: Any) -> None:
        _run_doctor(root, ctx)

    return doctor


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def enable(app: Any) -> None:
    """Enable murli on a ``typer.Typer`` application.

    This must be called before the app is first invoked.  Commands may be
    added to the app after calling ``enable()`` — the injection happens lazily
    at invocation time via the patched ``get_command`` function.
    """
    _enabled_ids.add(id(app))
    _patch_typer_get_command()


def get_writer(ctx: Any) -> Writer:
    """Return the ``Writer`` associated with the current invocation context."""
    # typer._click.core.Context is NOT the same class as click.Context.
    try:
        import typer._click.core as _tc
        if isinstance(ctx, _tc.Context):
            root_obj = ctx.find_root().obj or {}
            writer = root_obj.get(_WRITER_KEY)
            if writer is not None:
                return writer
            # Fallback: create a default writer when no writer was stored
            # (e.g. called outside a murli-enabled invocation).
            return Writer()
    except ImportError:
        pass
    raise TypeError(
        f"murli.typer.get_writer() requires a typer/click Context, got {type(ctx).__name__}"
    )


def annotate(cmd: Any, meta: Metadata) -> None:
    """Attach ``Metadata`` to a click/typer command."""
    from murli._adapters.click import annotate as _click_annotate
    _click_annotate(cmd, meta)
