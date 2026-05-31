from __future__ import annotations
from dataclasses import dataclass, field
from typing import Any


@dataclass
class FlagAnnotation:
    env: str = ""
    sensitive: bool = False
    persistent: bool = False
    mutually_exclusive_with: list[str] = field(default_factory=list)
    enum: list[str] = field(default_factory=list)
    pattern: str = ""
    profileable: bool = False


@dataclass
class ArgumentMetadata:
    name: str
    description: str = ""
    required: bool = False
    type: str = "string"


@dataclass
class FlagSchema:
    name: str
    description: str = ""
    type: str = "string"
    required: bool = False
    default: str = ""
    short: str = ""
    env: str = ""
    sensitive: bool = False
    persistent: bool = False
    mutually_exclusive_with: list[str] = field(default_factory=list)
    enum: list[str] = field(default_factory=list)
    pattern: str = ""
    profileable: bool = False


@dataclass
class ReturnSchema:
    description: str = ""
    type: str = "object"
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class Example:
    command: str
    description: str = ""
    expected_exit_code: int = 0


@dataclass
class SafetyBlock:
    read_only: bool = False
    idempotent: bool = False
    destructive: bool = False
    dry_run_supported: bool = False


@dataclass
class DescribeCommandSchema:
    name: str
    summary: str
    agent_description: str = ""
    when_to_use: str = ""
    idempotent: bool = False
    mutating: bool = False
    arguments: list[ArgumentMetadata] = field(default_factory=list)
    flags: list[FlagSchema] = field(default_factory=list)
    returns: ReturnSchema | None = None
    examples: list[Example] = field(default_factory=list)
    subcommands: list[DescribeCommandSchema] = field(default_factory=list)
    safety: SafetyBlock | None = None


@dataclass
class DescribeOutput:
    name: str
    summary: str
    schema_version: str
    tool_version: str
    capabilities: list[str] = field(default_factory=list)
    profiles: list[str] = field(default_factory=list)
    commands: list[DescribeCommandSchema] = field(default_factory=list)


@dataclass
class Metadata:
    agent_description: str = ""
    when_to_use: str = ""
    idempotent: bool = False
    mutating: bool = False
    dry_runnable: bool = False
    destructive: bool = False
    arguments: list[ArgumentMetadata] = field(default_factory=list)
    returns: ReturnSchema | None = None
    examples: list[Example] = field(default_factory=list)
    flag_annotations: dict[str, FlagAnnotation] = field(default_factory=dict)


import re
from typing import IO as _IO

_KEBAB_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")


def check_conventions(
    command_names: list[str],
    flag_names: list[str],
    out: _IO,
) -> int:
    issues = 0
    for name in command_names:
        if not _KEBAB_RE.match(name):
            print(f"command '{name}': use lowercase-kebab-case (e.g. 'my-cmd')", file=out)
            issues += 1
    for name in flag_names:
        clean = name.lstrip("-")
        if clean and not _KEBAB_RE.match(clean):
            print(f"flag '{name}': use lowercase-kebab-case (e.g. '--my-flag')", file=out)
            issues += 1
    return issues


def apply_flag_annotation(fs: FlagSchema, ann: FlagAnnotation) -> None:
    if ann.env:
        fs.env = ann.env
    if ann.sensitive:
        fs.sensitive = True
    if ann.persistent:
        fs.persistent = True
    if ann.mutually_exclusive_with:
        fs.mutually_exclusive_with = list(ann.mutually_exclusive_with)
    if ann.enum:
        fs.enum = list(ann.enum)
    if ann.pattern:
        fs.pattern = ann.pattern
    if ann.profileable:
        fs.profileable = True


def format_agents_md(out: "DescribeOutput") -> str:
    lines: list[str] = [f"# {out.name}", ""]
    if out.summary:
        lines += [out.summary, ""]
    if out.commands:
        lines.append("## Commands")
        for cmd in out.commands:
            lines.append(f"\n### `{cmd.name}`")
            if cmd.summary:
                lines += ["", cmd.summary]
            if cmd.agent_description:
                lines += ["", cmd.agent_description]
            if cmd.when_to_use:
                lines += ["", f"**When to use:** {cmd.when_to_use}"]
            if cmd.flags:
                lines += ["", "**Flags:**"]
                for flag in cmd.flags:
                    req = " *(required)*" if flag.required else ""
                    default_str = f" (default: `{flag.default}`)" if flag.default else ""
                    lines.append(f"- `--{flag.name}` `{flag.type}`{req}{default_str}: {flag.description}")
            if cmd.arguments:
                lines += ["", "**Arguments:**"]
                for arg in cmd.arguments:
                    req = " *(required)*" if arg.required else ""
                    lines.append(f"- `{arg.name}` `{arg.type}`{req}: {arg.description}")
            if cmd.examples:
                lines += ["", "**Examples:**"]
                for ex in cmd.examples:
                    entry = f"- `{ex.command}`"
                    if ex.description:
                        entry += f" — {ex.description}"
                    lines.append(entry)
    return "\n".join(lines)
