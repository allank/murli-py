from __future__ import annotations
from typing import Any

from murli._core.writer import Writer, OutputFormat, ProgressEvent, VALID_OUTPUT_FORMATS
from murli._core.errors import (
    AgentError,
    EXIT_OK, EXIT_USER_ERROR, EXIT_TOOL_ERROR, EXIT_PARTIAL,
    EXIT_TIMEOUT, EXIT_NOT_FOUND, EXIT_PERMISSION, EXIT_CONFLICT,
    EXIT_RATE_LIMITED, EXIT_CANCELLED,
)
from murli._core.schema import (
    Metadata, DescribeCommandSchema, DescribeOutput,
    FlagSchema, FlagAnnotation, ArgumentMetadata, ReturnSchema,
    Example, SafetyBlock,
    check_conventions, format_agents_md, apply_flag_annotation,
)
from murli._core.profiles import Profile, ProfileStore, load_profile_store, profile_path
from murli._core.logger import Logger, new_logger


def enable(app: Any) -> None:
    try:
        import click as _click
        if isinstance(app, _click.Command):
            from murli._adapters.click import enable as _click_enable
            _click_enable(app)
            return
    except ImportError:
        pass

    try:
        import typer as _typer
        if isinstance(app, _typer.Typer):
            from murli._adapters.typer import enable as _typer_enable
            _typer_enable(app)
            return
    except ImportError:
        pass

    import argparse as _argparse
    if isinstance(app, _argparse.ArgumentParser):
        from murli._adapters.argparse import enable as _argparse_enable
        _argparse_enable(app)
        return

    raise TypeError(
        f"murli.enable() does not support {type(app).__name__}. "
        "Pass a click.Group, typer.Typer, or argparse.ArgumentParser."
    )


def annotate(app: Any, meta: Metadata) -> None:
    try:
        import typer as _typer
        if isinstance(app, _typer.Typer):
            setattr(app, "_murli_meta", meta)
            return
    except ImportError:
        pass

    try:
        import click as _click
        if isinstance(app, _click.Command):
            from murli._adapters.click import annotate as _click_annotate
            _click_annotate(app, meta)
            return
    except ImportError:
        pass

    import argparse as _argparse
    if isinstance(app, _argparse.ArgumentParser):
        from murli._adapters.argparse import annotate as _argparse_annotate
        _argparse_annotate(app, meta)
        return

    raise TypeError(f"murli.annotate() does not support {type(app).__name__}.")


def get_writer(ctx: Any) -> Writer:
    try:
        import typer._click.core as _tc
        if isinstance(ctx, _tc.Context):
            from murli._adapters.typer import get_writer as _typer_get
            return _typer_get(ctx)
    except ImportError:
        pass

    try:
        import click as _click
        if isinstance(ctx, _click.Context):
            from murli._adapters.click import get_writer as _get
            return _get(ctx)
    except ImportError:
        pass
    raise TypeError(
        f"murli.get_writer() received unsupported context type {type(ctx).__name__}."
    )


def parse(parser: Any, args: list[str] | None = None):
    import argparse as _argparse
    if isinstance(parser, _argparse.ArgumentParser):
        from murli._adapters.argparse import parse as _parse
        return _parse(parser, args)
    raise TypeError(
        f"murli.parse() requires an argparse.ArgumentParser, got {type(parser).__name__}."
    )


try:
    import click as _click
    from murli._adapters.click import pass_writer
except ImportError:
    pass
