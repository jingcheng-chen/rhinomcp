import asyncio
import copy
import json
from unittest.mock import Mock

import pytest
from experiments.runner import run_session
from experiments.workflow.compare import description_only, summarize
from experiments.workflow.native_mcp import Gateway


def test_suffix_changes_only_description(tmp_path):
    async def check():
        a = [
            t.model_dump(by_alias=True)
            for t in await Gateway(1, "a", 2, tmp_path / "log").definitions()
        ]
        b = [
            t.model_dump(by_alias=True)
            for t in await Gateway(
                1, "b", 2, tmp_path / "log", description_suffix="\nAnchor guidance"
            ).definitions()
        ]
        description_only(a, b)
        corrupt = copy.deepcopy(b)
        corrupt[0]["inputSchema"]["properties"]["type"]["default"] = "SPHERE"
        with pytest.raises(ValueError, match="only"):
            description_only(a, corrupt)
        with pytest.raises(ValueError, match="No intervention"):
            description_only(a, a)

    asyncio.run(check())


def row(arm, calls, verdict="pass", failed=0, findings=None, run_id=None):
    return {
        "id": run_id or f"{arm}-{calls}-{verdict}-{failed}",
        "family": "primitives",
        "arm": arm,
        "task_verdict": verdict,
        "elapsed_seconds": 1,
        "metrics": {"mcp_attempts": calls, "failed_calls": failed},
        "flaws": {"findings": list(findings or [])},
    }


def test_faster_failure_is_not_improvement():
    result = summarize(
        [
            row("baseline", 5, run_id="b1"),
            row("baseline", 5, run_id="b2"),
            row("candidate", 1, "fail", run_id="c1"),
            row("candidate", 1, "fail", run_id="c2"),
        ],
        4,
    )
    assert result["status"] == "rejected"
    assert result["promotion_authorized"] is False


def test_incomplete_and_regression_cannot_pass():
    assert summarize([row("baseline", 5)], 2)["status"] == "incomplete"
    assert (
        summarize(
            [
                row("baseline", 5, run_id="b1"),
                row("baseline", 5, run_id="b2"),
                row("candidate", 3, run_id="c1"),
                row(
                    "candidate",
                    3,
                    failed=1,
                    findings=[
                        {
                            "category": "failed_call",
                            "subtype": "missing_layer",
                            "call_ids": ["x"],
                        }
                    ],
                    run_id="c2",
                ),
            ],
            4,
        )["status"]
        == "inconclusive"
    )
    assert (
        summarize(
            [
                row("baseline", 5, run_id="b1"),
                row("baseline", 5, run_id="b2"),
                row("candidate", 3, run_id="c1"),
                row("candidate", 3, run_id="c2"),
            ],
            4,
        )["status"]
        == "benefit_observed"
    )


def test_every_family_must_benefit():
    def family(name, candidate_calls):
        return [
            {**row(arm, calls, run_id=f"{name}-{arm}-{n}"), "family": name}
            for arm, calls in (("baseline", 5), ("candidate", candidate_calls))
            for n in range(2)
        ]

    mixed = summarize(family("primitives", 3) + family("solids", 5), 8)
    assert mixed["families"]["primitives"]["criterion_met"] is True
    assert mixed["families"]["solids"]["criterion_met"] is False
    assert mixed["status"] == "no_benefit_established"
    both = summarize(family("primitives", 3) + family("solids", 3), 8)
    assert both["status"] == "benefit_observed"


def test_two_pairs_split_by_family_under_keep_rule_v2():
    findings = [
        {
            "category": "failed_call",
            "subtype": "host_execution_refusal",
            "call_ids": ["blocked"],
        }
    ]
    rows = [
        row("baseline", 5, run_id="b1"),
        row("baseline", 5, run_id="b2"),
        row("candidate", 3, failed=1, findings=findings, run_id="c1"),
        row("candidate", 3, run_id="c2"),
    ]
    result = summarize(rows, 4)
    assert result["status"] == "benefit_observed"
    assert result["families"]["primitives"]["candidate"]["gateway_failed_calls"] == 1
    assert (
        result["families"]["primitives"]["candidate"]["non_gateway_failed_calls"] == 0
    )


def test_explicit_agent_reaches_cli_without_other_config(tmp_path, monkeypatch):
    def popen(command, **kwargs):
        assert command[command.index("--model") + 1] == "gpt-5.6-terra"
        assert 'model_reasoning_effort="medium"' in command
        assert "--ignore-user-config" in command
        (tmp_path / "session/result.json").write_text("{}")
        return Mock(returncode=0, communicate=Mock())

    monkeypatch.setattr("experiments.runner.subprocess.Popen", popen)
    run_session(
        tmp_path / "session",
        "task",
        {"type": "object"},
        1,
        agent_config={"model": "gpt-5.6-terra", "reasoning_effort": "medium"},
    )
    invocation = json.loads((tmp_path / "session/invocation.json").read_text())
    assert "--model" in invocation["command"]


def test_bad_agent_configuration_rejected_before_launch(tmp_path):
    with pytest.raises(ValueError):
        run_session(
            tmp_path / "session",
            "task",
            {},
            1,
            agent_config={"model": "x", "reasoning_effort": "bogus"},
        )
    assert not (tmp_path / "session").exists()


def test_adopted_guidance_cannot_be_measured_as_a_new_intervention(tmp_path):
    from experiments.runner import ROOT

    suffix = (ROOT / "experiments/workflow/placement-guidance.txt").read_text()

    async def check():
        with pytest.raises(ValueError, match="already present"):
            await Gateway(
                1, "owner", 2, tmp_path / "log", description_suffix=suffix
            ).definitions()

    asyncio.run(check())
