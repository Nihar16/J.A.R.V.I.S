"""validate() and run_tool(): the checks on the AI's arguments before any tool runs."""

import pytest

import tools
from tools import run_tool, validate


@pytest.fixture
def sample_tool():
    """A throwaway tool covering each argument type, removed again after the test."""
    calls = []

    @tools.tool("Test tool.",
                {"text": {"type": "string"},
                 "count": {"type": "integer"},
                 "level": {"type": "number"},
                 "flag": {"type": "boolean"},
                 "items": {"type": "array"},
                 "mode": {"type": "string", "enum": ["fast", "slow"]}},
                optional=("count", "level", "flag", "items", "mode"))
    def _sample(text, count=1, level=0.0, flag=False, items=None, mode="fast"):
        calls.append(dict(text=text, count=count, level=level, flag=flag, items=items, mode=mode))
        return "ran"

    yield "_sample", calls
    del tools.TOOLS["_sample"]


def test_valid_arguments_pass(sample_tool):
    name, _ = sample_tool
    assert validate(name, {"text": "hi", "count": 2, "level": 0.5, "flag": True,
                           "items": ["a"], "mode": "slow"}) is None


def test_optional_arguments_can_be_left_out(sample_tool):
    name, _ = sample_tool
    assert validate(name, {"text": "hi"}) is None


@pytest.mark.parametrize("args, problem", [
    ({}, "missing required argument 'text'"),
    ({"text": ""}, "missing required argument 'text'"),
    ({"text": None}, "missing required argument 'text'"),
    ({"text": "hi", "colour": "red"}, "unknown argument 'colour'"),
    ({"text": 5}, "'text' should be a string"),
    ({"text": "hi", "count": 1.5}, "'count' should be an integer"),
    ({"text": "hi", "count": True}, "'count' should be an integer"),
    ({"text": "hi", "level": False}, "'level' should be a number"),
    ({"text": "hi", "count": "lots"}, "'count' should be an integer, got 'lots'"),
    ({"text": "hi", "flag": "yes"}, "'flag' should be a boolean"),
    ({"text": "hi", "items": "a,b"}, "'items' should be an array"),
    ({"text": "hi", "mode": "medium"}, "'mode' must be one of ['fast', 'slow']"),
])
def test_bad_arguments_are_described(sample_tool, args, problem):
    name, _ = sample_tool
    assert validate(name, args) == problem


def test_arguments_must_be_an_object(sample_tool):
    name, _ = sample_tool
    assert validate(name, ["hi"]) == "arguments must be an object"


def test_numbers_sent_as_text_are_converted(sample_tool):
    """Small local models often send "60" instead of 60."""
    name, calls = sample_tool
    args = {"text": "hi", "count": "60", "level": "0.25"}
    assert validate(name, args) is None
    assert args == {"text": "hi", "count": 60, "level": 0.25}
    run_tool(name, {"text": "hi", "count": "3"})
    assert calls[-1]["count"] == 3


def test_run_tool_refuses_invalid_input_without_running(sample_tool):
    name, calls = sample_tool
    text, is_error = run_tool(name, {"text": "hi", "count": "lots"})
    assert is_error
    assert text.startswith(f"INVALID_INPUT for {name}:")
    assert calls == []


def test_run_tool_accepts_arguments_as_a_json_string(sample_tool):
    name, calls = sample_tool
    assert run_tool(name, '{"text": "hi", "mode": "slow"}') == ("ran", False)
    assert calls[-1]["mode"] == "slow"


def test_run_tool_reports_unparseable_json(sample_tool):
    name, calls = sample_tool
    text, is_error = run_tool(name, '{"text": ')
    assert is_error and "Could not parse arguments" in text
    assert calls == []


def test_run_tool_unknown_tool():
    assert run_tool("make_coffee_now", {}) == ("Unknown tool: make_coffee_now", True)


def test_run_tool_reports_failures_instead_of_crashing():
    @tools.tool("Always fails.")
    def _broken():
        raise RuntimeError("boom")
    try:
        assert run_tool("_broken", {}) == ("_broken failed: boom", True)
    finally:
        del tools.TOOLS["_broken"]


def test_every_registered_schema_is_well_formed():
    """Each tool's required list names real parameters with a known type, so validate() can check them."""
    assert len(tools.TOOLS) > 20  # base tools plus the demo smart home and inbox
    for name, t in tools.TOOLS.items():
        props = t["parameters"]["properties"]
        assert set(t["parameters"]["required"]) <= set(props), name
        for key, spec in props.items():
            assert spec.get("type") in tools.JSON_TYPES, f"{name}.{key}"
