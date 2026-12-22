import pytest

from experiments.workflow import keep_rule


def row(
    run_id,
    arm,
    *,
    passed=True,
    calls=4,
    raw_failed=0,
    findings=None,
    task="task",
    seconds=10,
):
    return {
        "id": run_id,
        "task": task,
        "arm": arm,
        "task_verdict": "pass" if passed else "fail",
        "metrics": {"mcp_attempts": calls, "failed_calls": raw_failed},
        "elapsed_seconds": seconds,
        "flaws": {"findings": list(findings or [])},
    }


def failed_call(run_id, subtype, call_id=None, category="failed_call"):
    return {
        "id": f"{run_id}:{call_id or subtype}",
        "category": category,
        "subtype": subtype,
        "tool": "gh_build_graph",
        "confidence": "observed",
        "call_ids": [call_id or f"{run_id}-{subtype}"],
        "cost_call_ids": [call_id or f"{run_id}-{subtype}"],
    }


def arm_rows(arm, signature):
    """Two runs per arm; signature is a list of (passed, calls, raw, findings)."""
    return [
        row(
            f"{arm}-{index}",
            arm,
            passed=passed,
            calls=calls,
            raw_failed=raw,
            findings=findings,
        )
        for index, (passed, calls, raw, findings) in enumerate(signature)
    ]


def verdict(baseline, candidate):
    return keep_rule.task_verdict(
        arm_rows("baseline", baseline), arm_rows("candidate", candidate)
    )


def test_gateway_causes_are_excluded_from_the_failed_call_gate():
    findings = [
        failed_call("r", "host_component_refusal", "c1"),
        failed_call("r", "missing_layer", "c2"),
    ]
    counts = keep_rule.failure_breakdown(
        row("r", "candidate", raw_failed=2, findings=findings)
    )
    assert counts == {
        "raw_failed_calls": 2,
        "gateway_failed_calls": 1,
        "non_gateway_failed_calls": 1,
    }


def test_missing_findings_are_refused_not_counted_as_non_gateway():
    with pytest.raises(ValueError, match="flaw findings"):
        keep_rule.failure_breakdown(
            {
                "id": "r",
                "metrics": {"failed_calls": 1},
            }
        )


def test_failed_call_ids_are_deduplicated_and_unclassified_calls_are_conservative():
    findings = [
        failed_call("r", "gateway_scope", "c1"),
        failed_call("r", "gateway_scope", "c1"),
        failed_call("r", "missing_layer", "c1"),
        failed_call("r", "missing_layer", "c2"),
    ]
    counts = keep_rule.failure_breakdown(
        row("r", "candidate", raw_failed=3, findings=findings)
    )
    # c1 is gateway-caused even though a second finding names a missing layer;
    # c2 is non-gateway; the third raw failure has no finding and counts against
    # the candidate (only explicit gateway causes are excluded).
    assert counts["gateway_failed_calls"] == 1
    assert counts["non_gateway_failed_calls"] == 2


def gateway_findings(run_id, count):
    return [
        failed_call(run_id, "host_component_refusal", f"{run_id}-{index}")
        for index in range(count)
    ]


def test_gateway_only_failure_increase_cannot_block_a_measured_benefit():
    result = verdict(
        [
            (True, 10, 2, gateway_findings("b1", 2)),
            (True, 10, 2, gateway_findings("b2", 2)),
        ],
        [
            (True, 8, 4, gateway_findings("c1", 4)),
            (True, 8, 4, gateway_findings("c2", 4)),
        ],
    )
    assert result["failed_call_gate"] == "pass"
    assert result["observed_benefit"] is True
    assert result["status"] == "benefit_observed"
    assert result["candidate"]["failed_calls"] == 8
    assert result["candidate"]["non_gateway_failed_calls"] == 0
    assert result["candidate"]["gateway_failed_calls"] == 8
    assert result["baseline"]["non_gateway_failed_calls"] == 0


def test_one_non_gateway_failure_difference_is_inconclusive_not_rejected():
    result = verdict(
        [(True, 10, 0, [])] * 2,
        [
            (True, 8, 1, [failed_call("c", "missing_layer", "c1")]),
            (True, 8, 0, []),
        ],
    )
    assert result["failed_call_gate"] == "inconclusive"
    assert result["rejected"] is False
    assert result["observed_benefit"] is False
    assert result["status"] == "inconclusive"


def test_two_non_gateway_failure_difference_rejects_even_with_fewer_calls():
    result = verdict(
        [(True, 10, 0, [])] * 2,
        [
            (True, 4, 2, [failed_call("c", "missing_layer", "c1")]),
            (True, 4, 0, []),
        ],
    )
    assert result["failed_call_gate"] == "regression"
    assert result["rejected"] is True
    assert result["observed_benefit"] is False
    assert result["status"] == "rejected"


def test_lost_success_is_rejected():
    lost = verdict([(True, 10, 0, [])] * 2, [(True, 8, 0, []), (False, 8, 0, [])])
    assert lost["correctness_regression"] is True
    assert lost["rejected"] is True
    assert lost["status"] == "rejected"


@pytest.mark.parametrize("candidate_passes", [0, 1])
def test_candidate_failure_without_lost_success_is_inconclusive(candidate_passes):
    result = verdict(
        [(False, 10, 0, [])] * 2,
        [(index < candidate_passes, 8, 0, []) for index in range(2)],
    )
    assert result["correctness_gate"] == "candidate_failure"
    assert result["rejected"] is False
    assert result["observed_benefit"] is False
    assert result["status"] == "inconclusive"
    assert keep_rule.comparison_verdict({"a": result}, True)["verdict"] == (
        "inconclusive"
    )


def test_partial_correctness_gain_cannot_excuse_two_more_real_failures():
    result = verdict(
        [(False, 10, 0, [])] * 2,
        [
            (True, 8, 2, [failed_call("c", "missing_layer", "c1")]),
            (False, 8, 0, []),
        ],
    )
    assert result["status"] == "rejected"


def test_correctness_gain_is_benefit_only_when_every_candidate_run_passes():
    result = verdict([(False, 10, 0, []), (True, 10, 0, [])], [(True, 8, 0, [])] * 2)
    assert result["observed_benefit"] is True
    assert result["status"] == "benefit_observed"


def test_no_improvement_is_no_benefit_not_a_rejection():
    result = verdict([(True, 10, 0, [])] * 2, [(True, 10, 0, [])] * 2)
    assert result["rejected"] is False
    assert result["observed_benefit"] is False
    assert result["status"] == "no_benefit_established"


def test_improved_calls_with_one_more_non_gateway_failure_is_not_benefit():
    result = verdict(
        [(True, 10, 0, [])] * 2,
        [(True, 8, 0, []), (True, 8, 1, [failed_call("c", "missing_layer", "c1")])],
    )
    assert result["status"] == "inconclusive"
    assert result["observed_benefit"] is False


def test_one_pair_is_incomplete():
    result = keep_rule.task_verdict(
        [row("b", "baseline")],
        [row("c", "candidate")],
    )
    assert result["status"] == "incomplete"
    assert result["observed_benefit"] is False


def test_comparison_verdict_aggregates_rejections_and_inconclusive_differences():
    harmless = {
        "status": "benefit_observed",
        "rejected": False,
        "failed_call_gate": "pass",
        "observed_benefit": True,
    }
    inconclusive = {
        "status": "inconclusive",
        "rejected": False,
        "failed_call_gate": "inconclusive",
        "observed_benefit": False,
    }
    rejected = {
        "status": "rejected",
        "rejected": True,
        "failed_call_gate": "regression",
        "observed_benefit": False,
    }
    assert (
        keep_rule.comparison_verdict({"a": harmless}, True)["status"]
        == "benefit_observed"
    )
    assert (
        keep_rule.comparison_verdict({"a": harmless, "b": inconclusive}, True)["status"]
        == "inconclusive"
    )
    assert (
        keep_rule.comparison_verdict({"a": harmless, "b": rejected}, True)["status"]
        == "rejected"
    )
    assert (
        keep_rule.comparison_verdict({"a": harmless}, False)["status"] == "incomplete"
    )
