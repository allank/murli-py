# murli-py Design Spec

**Date:** 2026-05-28
**Status:** Approved

## Overview

`murli-py` is a Python port of [murli](https://murli.allankent.com/) — a middleware layer that makes CLI tools dual-audience: human-readable when run interactively, structured JSON when piped to an AI agent or script. It targets feature parity with the Go v1 API across three Python CLI frameworks: `click`, `typer`, and `argparse`.

---

## Architecture & Package Layout

Protocol-based adapter architecture. A `MurliAdapter` `typing.Protocol` defines the contract each framework adapter must implement. The core is pure Python with no framework dependencies. Framework adapters live in `murli._adapters` and are exposed as public submodules.

```
murli/
├── __init__.py              # re-exports: enable, annotate,
│                            #             parse (argparse only — wraps parse_args()),
│                            #             pass_writer, get_writer (click/typer only),
│                            #             Writer, AgentError, Metadata,
│                            #             load_profile_store, ProfileStore, Profile,
│                            #             check_conventions, format_agents_md
├── _core/
│   ├── writer.py            # Writer class — all output methods
│   ├── errors.py            # AgentError, convenience constructors
│   ├── profiles.py          # ProfileStore, Profile (platformdirs-backed)
│   ├── schema.py            # DescribeCommandSchema, DescribeOutput, Metadata,
│   │                        # FlagSchema, ArgumentMetadata, ReturnSchema, Example
│   ├── logger.py            # Logger class
│   └── protocol.py          # MurliAdapter Protocol
├── _adapters/
│   ├── click.py             # click adapter
│   ├── typer.py             # thin typer shim → delegates to click adapter
│   └── argparse.py          # argparse adapter
├── click.py                 # public: from murli._adapters.click import *
├── typer.py                 # public: from murli._adapters.typer import *
└── argparse.py              # public: from murli._adapters.argparse import *
```

**Data flow:**
1. `murli.enable(app)` → inspects type → picks adapter → injects flags + mounts subcommands
2. Handler calls `murli.get_writer(ctx)` or `@murli.pass_writer` → returns `Writer` bound to invocation flags
3. `Writer` detects TTY on construction → all output methods route accordingly
4. `--schema` flag → adapter calls `emit_schema()` → prints JSON, `sys.exit(0)`
5. `describe` subcommand → builds `DescribeOutput` tree → prints JSON

**`murli.enable()` dispatch:**
```python
def enable(app):
    if isinstance(app, click.BaseCommand):
        _adapters.click.enable(app)
    elif isinstance(app, typer.Typer):
        _adapters.typer.enable(app)
    elif isinstance(app, argparse.ArgumentParser):
        _adapters.argparse.enable(app)
    else:
        raise TypeError(f"Unsupported app type: {type(app)}")
```

---

## Writer API

```python
Writer(
    stdout: IO = sys.stdout,
    stderr: IO = sys.stderr,
    agent_mode: bool = False,       # True if --agent or stdout not a TTY
    output_format: OutputFormat | None = None,
    protocol_version: str = "0.2",
    force: bool = False,
    dry_run: bool = False,
    tool_version: str = "",         # auto-populated from importlib.metadata
)
```

### Output Methods

| Method | TTY | Agent |
|--------|-----|-------|
| `write_success(human_text, json_payload)` | prints human_text to stdout | `{"status":"ok","result":...}` to stdout |
| `write_plan(human_text, plan)` | prints human_text to stdout | `{"status":"plan","plan":...}` to stdout |
| `write_error(err: AgentError)` | message to stderr + sys.exit | JSON envelope to stdout + sys.exit |
| `write_event(v)` | no-op (or stderr in debug) | NDJSON line to stdout |
| `write_progress(evt: ProgressEvent)` | message to stderr | `{"event":"progress",...}` NDJSON to stdout |
| `log(msg)` | stderr | stderr |
| `flush()` | flush stdout + stderr | flush stdout + stderr |

### State Accessors

`is_tty() -> bool`, `is_forced() -> bool`, `is_dry_run() -> bool`, `format() -> OutputFormat`, `protocol_version() -> str`

### OutputFormat Enum

`TEXT`, `JSON`, `NDJSON`

### JSON Envelopes

**Success:**
```json
{"status":"ok","schema_version":"1.0","tool_version":"1.0.0","message":"...","result":{}}
```

**Error:**
```json
{"status":"error","code":1,"error":"user_error","message":"...","suggestion":"...","recoverable":true,"schema_version":"1.0","tool_version":"1.0.0"}
```

**Plan:**
```json
{"status":"plan","schema_version":"1.0","tool_version":"1.0.0","message":"...","plan":{}}
```

**Progress (NDJSON):**
```json
{"event":"progress","stage":"read","current":1,"total":3,"percent":33,"eta_ms":4200}
```

---

## AgentError

```python
@dataclass
class AgentError(Exception):
    code: int
    error_type: str
    message: str
    suggestion: str = ""
    recoverable: bool = False
    valid_values: list[str] = field(default_factory=list)
    retry_after_ms: int = 0
    doc_url: str = ""
    field: str = ""
    # set automatically by write_error():
    schema_version: str = ""
    tool_version: str = ""

    @staticmethod
    def user_error(message: str, suggestion: str = "") -> "AgentError":
        return AgentError(code=1, error_type="user_error", message=message, suggestion=suggestion)

    @staticmethod
    def tool_error(message: str) -> "AgentError":
        return AgentError(code=2, error_type="tool_error", message=message)
```

---

## Framework Adapters

### Click

```python
# murli.click (or murli._adapters.click)
enable(group: click.BaseCommand) -> None
new_writer(ctx: click.Context) -> Writer
annotate(cmd: click.Command, meta: Metadata) -> None
emit_schema(cmd: click.Command) -> None
build_describe_tree(cmd: click.Command) -> DescribeCommandSchema

# Top-level convenience (re-exported from murli)
@murli.pass_writer          # injects writer: Writer as first param (like @click.pass_context)
murli.get_writer(ctx: click.Context) -> Writer
```

**What `enable()` does:**
1. Adds `--agent`, `--schema`, `--force`/`--yes`, `--dry-run`, `--profile` flags to root command
2. Registers an `invoke`/`result_callback` that constructs `Writer` from parsed flags and stores it on `ctx.obj`
3. Mounts `describe`, `doctor`, `profile` subcommands on root group
4. `--schema` flag triggers `emit_schema()` and `sys.exit(0)`

### Typer

Thin shim — extracts the underlying `click.Group` from `typer.Typer` and delegates to the click adapter.

```python
enable(app: typer.Typer) -> None
get_writer(ctx: typer.Context) -> Writer
annotate(cmd, meta: Metadata) -> None
```

### Argparse

The writer travels via the parsed `Namespace` (no context object exists).

```python
enable(parser: argparse.ArgumentParser) -> None
# Adds --agent, --force, --dry-run, --profile, --schema arguments

parse(parser: argparse.ArgumentParser, args=None) -> tuple[argparse.Namespace, Writer]
# Drop-in for parser.parse_args() — parses, constructs Writer, returns both

emit_schema(parser: argparse.ArgumentParser) -> None
annotate(parser: argparse.ArgumentParser, meta: Metadata) -> None
build_describe_tree(parser: argparse.ArgumentParser) -> DescribeCommandSchema
```

### Adapter Protocol

```python
class MurliAdapter(Protocol):
    def inject_flags(self, app: Any) -> None: ...
    def mount_subcommands(self, app: Any) -> None: ...
    def new_writer(self, context: Any) -> Writer: ...
    def emit_schema(self, app: Any) -> None: ...
    def build_describe_tree(self, app: Any) -> DescribeCommandSchema: ...
```

---

## Schema, Metadata & Auto-mounted Subcommands

### Metadata

```python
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
    flag_annotations: dict[str, str] = field(default_factory=dict)
```

### DescribeCommandSchema

```python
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
    subcommands: list["DescribeCommandSchema"] = field(default_factory=list)
    safety: SafetyBlock | None = None
```

### DescribeOutput (root schema response)

```python
@dataclass
class DescribeOutput:
    name: str
    summary: str
    schema_version: str
    tool_version: str
    capabilities: list[str]
    profiles: list[str] = field(default_factory=list)
    commands: list[DescribeCommandSchema] = field(default_factory=list)
```

### Auto-mounted Subcommands

All three are mounted by `enable()`:

- **`describe`** — prints full `DescribeOutput` JSON tree
- **`doctor`** — runs `check_conventions()` on all flag/command names, reports issues
- **`profile`** — subcommands: `list`, `set`, `delete`, `set-default`, `show`

### Utility Functions

```python
check_conventions(command_names: list[str], flag_names: list[str], out: IO) -> int
# Returns count of issues found; prints human-readable report

format_agents_md(out: DescribeOutput) -> str
# Generates AGENTS.md stub string from describe output
```

---

## Profiles

Storage: `platformdirs.user_config_dir(tool_name) / "profiles.json"`

```python
@dataclass
class Profile:
    flags: dict[str, str]

@dataclass
class ProfileStore:
    default: str = ""
    profiles: dict[str, Profile] = field(default_factory=dict)

    def get(self, name: str) -> Profile | None: ...
    def set(self, name: str, profile: Profile) -> None: ...
    def delete(self, name: str) -> None: ...
    def set_default(self, name: str) -> None: ...  # raises if name not found
    def names(self) -> list[str]: ...
    def save(self, tool_name: str) -> None: ...

def load_profile_store(tool_name: str) -> ProfileStore: ...
def profile_path(tool_name: str) -> Path: ...
```

`--profile <name>` at runtime: adapter loads the store, merges stored flags as argument defaults before the framework parses the remainder of `sys.argv`.

---

## Logger

```python
class Logger:
    def __init__(self, writer: IO, is_tty: bool): ...
    def log(self, line: str) -> None: ...
    def log_progress(self, line: str) -> None: ...
    def flush(self) -> None: ...

def new_logger(writer: IO, is_tty: bool) -> Logger: ...
```

---

## Packaging

```toml
# pyproject.toml
[project]
name = "murli"
requires-python = ">=3.10"
dependencies = ["platformdirs"]

[project.optional-dependencies]
click  = ["click>=8.0"]
typer  = ["typer>=0.9", "click>=8.0"]
all    = ["click>=8.0", "typer>=0.9"]
dev    = ["pytest", "pytest-cov", "click>=8.0", "typer>=0.9"]
# argparse is stdlib — no extra needed
```

---

## Testing Strategy

```
tests/
├── core/
│   ├── test_writer.py       # all output methods, TTY vs agent routing, envelope JSON
│   ├── test_errors.py       # AgentError constructors and serialisation
│   ├── test_profiles.py     # load/save/set-default with tmp_path
│   └── test_schema.py       # DescribeCommandSchema serialisation, Metadata dataclass
├── adapters/
│   ├── test_click.py        # enable(), --schema, --dry-run, pass_writer, describe/doctor/profile
│   ├── test_typer.py        # enable(), get_writer(), describe/doctor/profile
│   └── test_argparse.py     # enable(), parse(), --schema, annotate(), describe/doctor/profile
└── conftest.py              # captured_writer(), tmp_profile_dir() fixtures
```

Each adapter test file is guarded with `pytest.importorskip("click")` / `pytest.importorskip("typer")` so tests only run when the framework is installed.

**Tooling:** `pytest` + `pytest-cov`.

---

## Usage Examples

### Click

```python
import click
import murli
import murli.click as mclick

@click.group()
def cli(): pass

murli.enable(cli)
murli.annotate(cli, murli.Metadata(agent_description="My deployment tool", mutating=True))

@cli.command()
@murli.pass_writer
def deploy(writer):
    writer.write_success("Deployed", {"status": "ok"})

if __name__ == "__main__":
    cli()
```

### Typer

```python
import typer
import murli

app = typer.Typer()
murli.enable(app)

@app.command()
def deploy(ctx: typer.Context):
    writer = murli.get_writer(ctx)
    writer.write_success("Deployed", {"status": "ok"})

if __name__ == "__main__":
    app()
```

### Argparse

```python
import argparse
import murli
import murli.argparse as margparse

parser = argparse.ArgumentParser(description="My tool")
murli.enable(parser)
murli.annotate(parser, murli.Metadata(agent_description="My tool", mutating=True))
parser.add_argument("--env", required=True)

args, writer = murli.parse(parser)
writer.write_success(f"Deployed to {args.env}", {"env": args.env})
```
