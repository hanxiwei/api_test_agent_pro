from __future__ import annotations

import pytest

from lang_agent.chains import repair_chain
from lang_agent.chains.repair_chain import (
    _extract_code,
    _parse_verification_json,
    _safe_confidence,
    _safe_str_list,
    _validate_repaired_code,
    apply_repair_to_file,
    verify_fix,
)
from lang_agent.core.config import (
    HealSettings,
    MemorySettings,
    ModelSettings,
    Settings,
    VerifySettings,
)
from lang_agent.core.utils import RepairGateBlockedError


ORIGINAL = "def test_a():\n    assert True\n    assert 1 == 1\n"
VALID_REPAIRED = "def test_a():\n    assert True\n    assert 1 == 1\n"


def make_settings(*, verify_enable: bool = True, max_rejections: int = 1) -> Settings:
    return Settings(
        openapi_path="data/petstore.yaml",
        base_url="http://localhost:8000",
        output_dir="generated_tests",
        pytest_args=[],
        model=ModelSettings(provider="openai", name="gpt-4o-mini", temperature=0),
        heal=HealSettings(max_rounds=3),
        verify=VerifySettings(enable=verify_enable, max_rejections=max_rejections),
        memory=MemorySettings(enable_long_memory=False, chroma_dir=".chroma"),
    )


# ---- _extract_code ----

def test_extract_code_plain_text():
    assert _extract_code("  def test_a():\n    pass  ") == "def test_a():\n    pass\n"


def test_extract_code_python_fence():
    text = "```python\ndef test_a():\n    assert True\n```"
    assert _extract_code(text) == "def test_a():\n    assert True\n"


def test_extract_code_fence_without_language():
    text = "```\ndef test_a():\n    assert True\n```"
    assert _extract_code(text) == "def test_a():\n    assert True\n"


# ---- _validate_repaired_code ----

def test_validate_repaired_code_ok():
    _validate_repaired_code(ORIGINAL, VALID_REPAIRED)


def test_validate_repaired_code_assert_reduced():
    repaired = "def test_a():\n    assert True\n"
    with pytest.raises(RepairGateBlockedError):
        _validate_repaired_code(ORIGINAL, repaired)


def test_validate_repaired_code_missing_test_function():
    repaired = "def helper():\n    assert True\n"
    with pytest.raises(RepairGateBlockedError):
        _validate_repaired_code(ORIGINAL, repaired)


def test_validate_repaired_code_syntax_error():
    repaired = "def test_a():\n    assert True\n("
    with pytest.raises(RepairGateBlockedError):
        _validate_repaired_code(ORIGINAL, repaired)


# ---- apply_repair_to_file ----

def test_apply_repair_to_file_writes_content(tmp_path):
    target = tmp_path / "nested" / "test_x.py"
    result = apply_repair_to_file(target, VALID_REPAIRED)
    assert result == target
    assert target.read_text(encoding="utf-8") == VALID_REPAIRED


# ---- _safe_str_list ----

def test_safe_str_list_filters_and_strips():
    assert _safe_str_list(["a", " b ", "", "  "]) == ["a", "b"]


def test_safe_str_list_non_list():
    assert _safe_str_list("not-a-list") == []


# ---- _safe_confidence ----

def test_safe_confidence_valid():
    assert _safe_confidence(0.7) == 0.7


def test_safe_confidence_clamps_high():
    assert _safe_confidence(1.5) == 1.0


def test_safe_confidence_clamps_low():
    assert _safe_confidence(-0.2) == 0.0


def test_safe_confidence_invalid():
    assert _safe_confidence("oops") == 0.0


# ---- _parse_verification_json ----

def test_parse_verification_json_plain():
    assert _parse_verification_json('{"approved": true}') == {"approved": True}


def test_parse_verification_json_fenced():
    assert _parse_verification_json('```json\n{"approved": false}\n```') == {"approved": False}


# ---- verify_fix ----

def test_verify_fix_program_rule_rejects(monkeypatch):
    # 程序规则失败时不应调用 LLM
    called = {"hit": False}

    def fake_build(model):
        called["hit"] = True
        raise AssertionError("should not be called")

    monkeypatch.setattr(repair_chain, "build_chat_llm", fake_build)
    result = verify_fix(
        make_settings(),
        ORIGINAL,
        "def test_a():\n    assert True\n",
        "log",
        "AssertionError",
        "summary",
    )
    assert result.approved is False
    assert result.confidence == 1.0
    assert result.reasons
    assert result.feedback
    assert called["hit"] is False


def test_verify_fix_disabled_passes(monkeypatch):
    called = {"hit": False}

    def fake_build(model):
        called["hit"] = True
        raise AssertionError("should not be called")

    monkeypatch.setattr(repair_chain, "build_chat_llm", fake_build)
    result = verify_fix(
        make_settings(verify_enable=False),
        ORIGINAL,
        VALID_REPAIRED,
        "log",
        "AssertionError",
        "summary",
    )
    assert result.approved is True
    assert result.confidence == 1.0
    assert called["hit"] is False


def test_verify_fix_no_llm_passes(monkeypatch):
    monkeypatch.setattr(repair_chain, "build_chat_llm", lambda model: None)
    result = verify_fix(
        make_settings(),
        ORIGINAL,
        VALID_REPAIRED,
        "log",
        "AssertionError",
        "summary",
    )
    assert result.approved is True
    assert result.confidence == 1.0


def test_verify_fix_llm_parse_failure_falls_back(monkeypatch):
    class FakeLLM:
        def invoke(self, prompt):
            return "not a json"

    monkeypatch.setattr(repair_chain, "build_chat_llm", lambda model: FakeLLM())
    result = verify_fix(
        make_settings(),
        ORIGINAL,
        VALID_REPAIRED,
        "log",
        "AssertionError",
        "summary",
    )
    assert result.approved is True
    assert result.confidence == 0.5


def test_verify_fix_llm_rejects(monkeypatch):
    class FakeLLM:
        def invoke(self, prompt):
            return '{"approved": false, "confidence": 0.9, "reasons": ["弱化了断言"], "issues": ["删断言"]}'

    monkeypatch.setattr(repair_chain, "build_chat_llm", lambda model: FakeLLM())
    result = verify_fix(
        make_settings(),
        ORIGINAL,
        VALID_REPAIRED,
        "log",
        "AssertionError",
        "summary",
    )
    assert result.approved is False
    assert result.confidence == 0.9
    assert result.reasons == ("弱化了断言",)
    assert result.feedback == "删断言"
