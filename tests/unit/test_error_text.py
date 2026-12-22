"""The log search shortens long errors without losing what went wrong."""
from investigation.tools import shorten

FRAMES = "".join(f"\n    at step{n} (/app/node_modules/store/decoder.js:{n}:13)" for n in range(12))


def cut(error: str) -> str:
    return shorten({"error": error})["error"]


def test_a_python_traceback_keeps_its_end() -> None:
    trace = "Traceback (most recent call last):\n" + '  File "/app/main.py", line 1, in f\n' * 20 + "KeyError: 'id'"
    assert cut(trace) == trace[-300:]


def test_a_node_stack_keeps_the_message() -> None:
    found = cut("Error: OOM command not allowed when used memory > 'maxmemory'." + FRAMES)
    assert found.startswith("Error: OOM command not allowed") and len(found) <= 300


def test_a_java_stack_keeps_the_message_and_the_cause() -> None:
    found = cut("java.lang.RuntimeException: request failed" + FRAMES.replace("\n    at", "\n\tat")
                + "\nCaused by: java.io.IOException: disk full" + FRAMES)
    assert "request failed" in found and "disk full" in found and len(found) <= 300


def test_a_short_error_is_untouched() -> None:
    assert cut("boom") == "boom"
