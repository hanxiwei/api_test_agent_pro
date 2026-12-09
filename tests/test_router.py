from __future__ import annotations

from lang_agent.graph.router import (
    route_after_classification,
    route_after_retest,
    route_after_short_memory,
    route_after_test_run,
    route_after_verification,
)


def test_route_after_test_run_passed():
    assert route_after_test_run({"last_exit_code": 0, "failed_tests": []}) == "passed"


def test_route_after_test_run_failed():
    assert route_after_test_run({"last_exit_code": 1, "failed_tests": [{"name": "x"}]}) == "failed"


def test_route_after_test_run_errored():
    assert route_after_test_run({"last_exit_code": 2, "failed_tests": []}) == "errored"


def test_route_after_classification_api_bug():
    assert route_after_classification({"error_category": "api_bug"}) == "api_bug"


def test_route_after_classification_env_bug():
    assert route_after_classification({"error_category": "env_bug"}) == "env_bug"


def test_route_after_classification_code_bug_high_confidence():
    assert route_after_classification({"error_category": "code_bug", "diagnosis_confidence": 0.8}) == "code_bug"


def test_route_after_classification_code_bug_low_confidence_handoff():
    assert route_after_classification({"error_category": "code_bug", "diagnosis_confidence": 0.69}) == "handoff"


def test_route_after_classification_code_bug_missing_confidence():
    assert route_after_classification({"error_category": "code_bug"}) == "code_bug"


def test_route_after_classification_code_bug_bad_confidence():
    assert route_after_classification({"error_category": "code_bug", "diagnosis_confidence": "oops"}) == "code_bug"


def test_route_after_classification_unknown():
    assert route_after_classification({"error_category": "weird"}) == "unknown"


def test_route_after_short_memory_hit():
    assert route_after_short_memory({"short_memory_hit": True}) == "hit"


def test_route_after_short_memory_miss():
    assert route_after_short_memory({"short_memory_hit": False}) == "miss"


def test_route_after_retest_passed():
    assert route_after_retest({"last_exit_code": 0, "failed_tests": []}) == "passed"


def test_route_after_retest_retry():
    state = {"last_exit_code": 1, "failed_tests": [{}], "repair_round": 0, "max_rounds": 3}
    assert route_after_retest(state) == "retry"


def test_route_after_retest_handoff():
    state = {"last_exit_code": 1, "failed_tests": [{}], "repair_round": 3, "max_rounds": 3}
    assert route_after_retest(state) == "handoff"


def test_route_after_verification_approved():
    assert route_after_verification({"verification_approved": True}) == "approved"


def test_route_after_verification_reject_within_limit():
    state = {"verification_approved": False, "verify_rejections": 1, "max_verify_rejections": 1}
    assert route_after_verification(state) == "reject"


def test_route_after_verification_handoff_over_limit():
    state = {"verification_approved": False, "verify_rejections": 2, "max_verify_rejections": 1}
    assert route_after_verification(state) == "handoff"
