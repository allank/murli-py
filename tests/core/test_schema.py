import json
import dataclasses
from murli._core.schema import (
    Metadata, DescribeCommandSchema, DescribeOutput,
    FlagSchema, ArgumentMetadata, ReturnSchema, Example, SafetyBlock,
)


def test_metadata_defaults():
    m = Metadata()
    assert m.agent_description == ""
    assert m.idempotent is False
    assert m.mutating is False
    assert m.dry_runnable is False
    assert m.destructive is False
    assert m.arguments == []
    assert m.examples == []
    assert m.flag_annotations == {}


def test_describe_command_schema_defaults():
    s = DescribeCommandSchema(name="deploy", summary="Deploy the app")
    assert s.name == "deploy"
    assert s.summary == "Deploy the app"
    assert s.flags == []
    assert s.subcommands == []
    assert s.safety is None


def test_describe_output_fields():
    out = DescribeOutput(
        name="mytool",
        summary="A tool",
        schema_version="1.0",
        tool_version="2.0.0",
        capabilities=["agent", "schema"],
    )
    assert out.name == "mytool"
    assert out.capabilities == ["agent", "schema"]
    assert out.commands == []


def test_schema_serialises_to_json():
    schema = DescribeCommandSchema(
        name="deploy",
        summary="Deploy",
        flags=[FlagSchema(name="env", description="Environment", type="string", required=True)],
        arguments=[ArgumentMetadata(name="target", required=True)],
        examples=[Example(command="mytool deploy --env prod", description="Deploy to prod")],
    )
    d = dataclasses.asdict(schema)
    serialised = json.dumps(d)
    assert "deploy" in serialised
    assert "env" in serialised


def test_safety_block():
    s = SafetyBlock(read_only=False, idempotent=True, destructive=False, dry_run_supported=True)
    assert s.idempotent is True
    assert s.dry_run_supported is True


from io import StringIO
from murli._core.schema import check_conventions, format_agents_md


def test_check_conventions_valid_names():
    out = StringIO()
    issues = check_conventions(["deploy", "my-cmd"], ["env", "dry-run"], out)
    assert issues == 0
    assert out.getvalue() == ""


def test_check_conventions_detects_underscores():
    out = StringIO()
    issues = check_conventions(["my_cmd"], ["my_flag"], out)
    assert issues == 2
    assert "my_cmd" in out.getvalue()
    assert "my_flag" in out.getvalue()


def test_check_conventions_detects_uppercase():
    out = StringIO()
    issues = check_conventions(["Deploy"], ["ENV"], out)
    assert issues == 2


def test_check_conventions_single_char_ok():
    out = StringIO()
    issues = check_conventions(["v"], ["n"], out)
    assert issues == 0


def test_format_agents_md_basic():
    out = DescribeOutput(
        name="mytool",
        summary="My CLI tool",
        schema_version="1.0",
        tool_version="1.0.0",
        commands=[
            DescribeCommandSchema(
                name="deploy",
                summary="Deploy the app",
                agent_description="Deploys to a target environment",
                flags=[FlagSchema(name="env", type="string", required=True, description="Target env")],
                examples=[Example(command="mytool deploy --env prod", description="Deploy to prod")],
            )
        ],
    )
    md = format_agents_md(out)
    assert "# mytool" in md
    assert "deploy" in md
    assert "--env" in md
    assert "Deploy to prod" in md
