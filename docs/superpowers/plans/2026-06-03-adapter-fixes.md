# Adapter Fixes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fix two adapter bugs: (1) the click adapter injects `--output` even when the app defines its own; (2) the argparse adapter's `describe` command omits subcommands from its schema tree.

**Architecture:** Both fixes are surgical changes to existing adapter files. No new files. Fix 1 adds a tree-walking helper to `_adapters/click.py` and guards the `--output` injection. Fix 2 adds subparser recursion to `build_describe_tree` in `_adapters/argparse.py` and updates `_handle_describe` to use the recursive result.

**Tech Stack:** Python 3.10+, click 8+, argparse (stdlib), pytest

---

## File Map

| File | Change |
|---|---|
| `murli/_adapters/click.py` | Add `_has_output_option()`, guard `--output` injection in `_add_standard_options()` |
| `murli/_adapters/argparse.py` | Rewrite `build_describe_tree()` to recurse into `_SubParsersAction`; update `_handle_describe()` |
| `tests/adapters/test_click.py` | Add two tests for output collision detection |
| `tests/adapters/test_argparse.py` | Add two tests for describe tree recursion |

---

## Task 1: Fix click adapter — skip `--output` when app defines its own

**Files:**
- Modify: `murli/_adapters/click.py`
- Test: `tests/adapters/test_click.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/adapters/test_click.py`:

```python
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
    assert "agent" in param_names   # other flags still present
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
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
cd /Users/allank/Dev/murli/murli-py
uv run pytest tests/adapters/test_click.py::test_enable_skips_output_injection_when_subcommand_defines_it tests/adapters/test_click.py::test_enable_injects_output_when_no_collision -v
```

Expected: both FAIL — `test_enable_skips_output_injection_when_subcommand_defines_it` fails because `output` IS currently injected; `test_enable_injects_output_when_no_collision` passes (output is injected). Run both to establish the baseline.

- [ ] **Step 3: Add `_has_output_option` and guard the injection**

In `murli/_adapters/click.py`, add the helper immediately before `_add_standard_options`:

```python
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
```

In `_add_standard_options`, wrap the `--output` append with the guard. The existing block that appends `--output` is:

```python
    group.params.append(click.Option(
        ["--output"], default=None, metavar="FORMAT",
        expose_value=True,
        help="Output format: json | ndjson | text",
    ))
```

Replace it with:

```python
    if not _has_output_option(group):
        group.params.append(click.Option(
            ["--output"], default=None, metavar="FORMAT",
            expose_value=True,
            help="Output format: json | ndjson | text",
        ))
```

- [ ] **Step 4: Run tests — both must pass**

```bash
uv run pytest tests/adapters/test_click.py::test_enable_skips_output_injection_when_subcommand_defines_it tests/adapters/test_click.py::test_enable_injects_output_when_no_collision -v
```

Expected output:
```
PASSED tests/adapters/test_click.py::test_enable_skips_output_injection_when_subcommand_defines_it
PASSED tests/adapters/test_click.py::test_enable_injects_output_when_no_collision
```

- [ ] **Step 5: Run the full test suite to confirm no regressions**

```bash
uv run pytest tests/ -v
```

Expected: all previously passing tests still pass.

- [ ] **Step 6: Commit**

```bash
git -C /Users/allank/Dev/murli/murli-py add murli/_adapters/click.py tests/adapters/test_click.py
git -C /Users/allank/Dev/murli/murli-py commit -m "$(cat <<'EOF'
fix(click): skip --output injection when app defines its own output flag

The click adapter injected a global --output flag onto every root group
regardless of whether a subcommand already used that name. Apps that
define their own --output (e.g. for table/csv/json display format) ended
up with a semantic collision: two flags with the same name at different
levels, different meanings.

_has_output_option() now walks the full command tree at enable() time.
If any subcommand defines --output, the global murli --output flag is
not injected. All other murli flags (--agent, --force, --dry-run,
--schema, --profile) are unaffected.

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
EOF
)"
```

---

## Task 2: Fix argparse adapter — recurse into subparsers in `describe`

**Files:**
- Modify: `murli/_adapters/argparse.py`
- Test: `tests/adapters/test_argparse.py`

- [ ] **Step 1: Write failing tests**

Add to `tests/adapters/test_argparse.py`:

```python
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
```

- [ ] **Step 2: Run tests to confirm they fail**

```bash
uv run pytest tests/adapters/test_argparse.py::test_build_describe_tree_recurses_into_subparsers tests/adapters/test_argparse.py::test_build_describe_tree_filters_murli_internals -v
```

Expected: both FAIL — `tree.subcommands` is currently always empty.

- [ ] **Step 3: Rewrite `build_describe_tree` to recurse, update `_handle_describe`**

In `murli/_adapters/argparse.py`, replace the entire `build_describe_tree` function:

```python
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
                    subcommands.append(build_describe_tree(sub_parser))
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
```

Then replace `_handle_describe` to use `tree.subcommands` instead of wrapping the root parser:

```python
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
```

- [ ] **Step 4: Run tests — both must pass**

```bash
uv run pytest tests/adapters/test_argparse.py::test_build_describe_tree_recurses_into_subparsers tests/adapters/test_argparse.py::test_build_describe_tree_filters_murli_internals -v
```

Expected:
```
PASSED tests/adapters/test_argparse.py::test_build_describe_tree_recurses_into_subparsers
PASSED tests/adapters/test_argparse.py::test_build_describe_tree_filters_murli_internals
```

- [ ] **Step 5: Run the full test suite**

```bash
uv run pytest tests/ -v
```

Expected: all previously passing tests still pass.

- [ ] **Step 6: Commit and push**

```bash
git -C /Users/allank/Dev/murli/murli-py add murli/_adapters/argparse.py tests/adapters/test_argparse.py
git -C /Users/allank/Dev/murli/murli-py commit -m "$(cat <<'EOF'
fix(argparse): recurse into subparsers in build_describe_tree

The argparse adapter's describe command produced an empty commands list
because build_describe_tree skipped _SubParsersAction entirely. Apps
with nested subparsers (init, task create, task list, etc.) appeared
as a schema with no commands.

build_describe_tree now recurses into each subparser's choices, filtering
out murli's own injected subcommands (describe, doctor, profile).
_handle_describe updated to use tree.subcommands as the commands list
rather than wrapping the root parser directly.

Co-Authored-By: Claude Sonnet 4.6 <noreply@anthropic.com>
EOF
)"
git -C /Users/allank/Dev/murli/murli-py push
```
