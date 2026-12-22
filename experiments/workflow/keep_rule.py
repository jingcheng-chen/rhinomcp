"""Keep rule v2 verdicts shared by the workflow comparison gates.

Gateway-caused failed calls stay in the audit as friction observations but are
excluded from the failed-call gate. At least two non-gateway failures of
difference on one task (or a lost success) reject a candidate; a difference of
one is inconclusive and may be re-run with two additional frozen pairs. A candidate
that still fails a run without losing a success is also inconclusive: it cannot be
kept, but nothing shows it made the task worse.

Raw ``metrics.failed_calls`` remain in each summary for observation. The gate
uses only explicitly classified gateway causes from the run's flaw findings;
an unclassified failed call counts against the candidate.
"""

import statistics

GATEWAY_CAUSES = frozenset(
    {
        "host_execution_refusal",
        "host_component_refusal",
        "gateway_scope",
    }
)
REQUIRED_PAIRS = 2
REJECTION_DIFFERENCE = 2
ACCEPTANCE = "correctness_then_calls_v2"

_VERDICTS = {
    "benefit_observed": "keep",
    "rejected": "reject",
    "inconclusive": "inconclusive",
    "no_benefit_established": "no_benefit",
    "incomplete": "incomplete",
}


def failure_breakdown(row):
    """Split one run's failed calls into gateway-caused and gate-counted."""
    metrics = row.get("metrics")
    if not isinstance(metrics, dict) or "failed_calls" not in metrics:
        raise ValueError(f"Run {row.get('id')!r} has no failed_calls metric")
    raw = metrics["failed_calls"]
    if type(raw) is not int or raw < 0:
        raise ValueError(f"Run {row.get('id')!r} has an invalid failed_calls metric")
    verdict = row.get("flaws")
    findings = verdict.get("findings") if isinstance(verdict, dict) else None
    if not isinstance(findings, list):
        raise ValueError(
            f"Run {row.get('id')!r} has no flaw findings for the failed-call gate"
        )
    gateway_ids, non_gateway_ids = set(), set()
    for finding in findings:
        if not isinstance(finding, dict) or finding.get("category") != "failed_call":
            continue
        call_ids = finding.get("call_ids") or []
        if finding.get("subtype") in GATEWAY_CAUSES:
            gateway_ids.update(call_ids)
        else:
            non_gateway_ids.update(call_ids)
    # A reviewed gateway classification overrides an observed non-gateway one.
    non_gateway_ids -= gateway_ids
    unclassified = max(0, raw - len(gateway_ids | non_gateway_ids))
    return {
        "raw_failed_calls": raw,
        "gateway_failed_calls": len(gateway_ids),
        "non_gateway_failed_calls": len(non_gateway_ids) + unclassified,
    }


def arm_summary(rows):
    """Observation counts and the gate's non-gateway failure count for one arm."""
    rows = list(rows)
    counts = [failure_breakdown(row) for row in rows]
    return {
        "runs": len(rows),
        "passes": sum(row.get("task_verdict") == "pass" for row in rows),
        "failed_calls": sum(count["raw_failed_calls"] for count in counts),
        "gateway_failed_calls": sum(count["gateway_failed_calls"] for count in counts),
        "non_gateway_failed_calls": sum(
            count["non_gateway_failed_calls"] for count in counts
        ),
        "median_calls": statistics.median(
            row["metrics"]["mcp_attempts"] for row in rows
        )
        if rows
        else None,
        "median_seconds": statistics.median(row["elapsed_seconds"] for row in rows)
        if rows
        else None,
    }


def task_verdict(baseline_rows, candidate_rows):
    """Judge one task/family under keep rule v2."""
    baseline_rows, candidate_rows = list(baseline_rows), list(candidate_rows)
    baseline, candidate = arm_summary(baseline_rows), arm_summary(candidate_rows)
    ready = len(baseline_rows) == len(candidate_rows) >= REQUIRED_PAIRS
    delta = candidate["non_gateway_failed_calls"] - baseline["non_gateway_failed_calls"]
    correctness_regression = ready and candidate["passes"] < baseline["passes"]
    if not ready:
        correctness_gate = "incomplete"
    elif correctness_regression:
        correctness_gate = "regression"
    elif candidate["passes"] < candidate["runs"]:
        correctness_gate = "candidate_failure"
    else:
        correctness_gate = "pass"
    if not ready:
        failed_call_gate = "incomplete"
    elif delta >= REJECTION_DIFFERENCE:
        failed_call_gate = "regression"
    elif delta == 1:
        failed_call_gate = "inconclusive"
    else:
        failed_call_gate = "pass"
    rejected = correctness_regression or failed_call_gate == "regression"
    inconclusive = not rejected and (
        correctness_gate == "candidate_failure" or failed_call_gate == "inconclusive"
    )
    benefit = (
        ready
        and not rejected
        and candidate["passes"] == candidate["runs"]
        and (
            candidate["passes"] > baseline["passes"]
            or (
                baseline["passes"] == candidate["passes"]
                and candidate["median_calls"] < baseline["median_calls"]
                and delta <= 0
            )
        )
    )
    if not ready:
        status = "incomplete"
    elif rejected:
        status = "rejected"
    elif inconclusive:
        status = "inconclusive"
    elif benefit:
        status = "benefit_observed"
    else:
        status = "no_benefit_established"
    return {
        "baseline": baseline,
        "candidate": candidate,
        "non_gateway_failed_call_delta": delta,
        "failed_call_gate": failed_call_gate,
        "correctness_gate": correctness_gate,
        "correctness_regression": correctness_regression,
        "rejected": rejected,
        "observed_benefit": benefit,
        "status": status,
    }


def comparison_verdict(tasks, complete, *, require_all=False):
    """Aggregate task verdicts; pooled gains never hide a rejection.

    ``require_all`` demands a benefit on every task instead of at least one.
    """
    benefits = [task["observed_benefit"] for task in tasks.values()]
    if not complete or any(task["status"] == "incomplete" for task in tasks.values()):
        status = "incomplete"
    elif any(task["rejected"] for task in tasks.values()):
        status = "rejected"
    elif any(task["status"] == "inconclusive" for task in tasks.values()):
        status = "inconclusive"
    elif benefits and (all(benefits) if require_all else any(benefits)):
        status = "benefit_observed"
    else:
        status = "no_benefit_established"
    return {"status": status, "verdict": _VERDICTS[status]}


__all__ = [
    "ACCEPTANCE",
    "GATEWAY_CAUSES",
    "REJECTION_DIFFERENCE",
    "REQUIRED_PAIRS",
    "arm_summary",
    "comparison_verdict",
    "failure_breakdown",
    "task_verdict",
]
