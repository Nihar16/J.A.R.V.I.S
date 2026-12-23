"""Small helpers shared by the tests."""

import tools


def call(name, **args):
    """Run a tool the way the brains do (through validation). Returns the text, failing on errors."""
    text, is_error = tools.run_tool(name, args)
    assert not is_error, text
    return text
