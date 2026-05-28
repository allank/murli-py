"""Public re-exports for the click adapter."""
from murli._adapters.click import (
    enable,
    new_writer,
    get_writer,
    pass_writer,
    annotate,
    emit_schema,
    build_describe_tree,
)

__all__ = [
    "enable",
    "new_writer",
    "get_writer",
    "pass_writer",
    "annotate",
    "emit_schema",
    "build_describe_tree",
]
