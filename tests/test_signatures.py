from __future__ import annotations

from lang_agent.core.signatures import extract_error_signature, extract_error_type


def test_extract_error_type_name_error():
    log = (
        'Traceback (most recent call last):\n'
        '  File "t.py", line 1, in <module>\n'
        "NameError: name 'foo' is not defined"
    )
    assert extract_error_type(log) == "NameError"


def test_extract_error_type_type_error():
    assert extract_error_type("TypeError: unsupported operand type(s)") == "TypeError"


def test_extract_error_type_assertion():
    assert extract_error_type("AssertionError: assert 1 == 2") == "AssertionError"


def test_extract_error_type_unknown():
    assert extract_error_type("some random log line") == "UnknownError"


def test_extract_error_signature_empty():
    assert extract_error_signature("") == ""


def test_extract_error_signature_last_line_only():
    assert extract_error_signature("first line\nsecond line") == "second line"


def test_extract_error_signature_normalizes_numbers():
    assert extract_error_signature("line 42") == "line <num>"


def test_extract_error_signature_normalizes_hex():
    assert extract_error_signature("addr 0x1a2b") == "addr 0x<hex>"


def test_extract_error_signature_collapses_whitespace():
    assert extract_error_signature("a   b") == "a b"


def test_extract_error_signature_normalizes_backslash():
    assert extract_error_signature("C:\\path\\to") == "C:/path/to"


def test_extract_error_signature_truncates_to_300():
    assert extract_error_signature("x" * 400) == "x" * 300
