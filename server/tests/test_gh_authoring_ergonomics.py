"""Grasshopper preview policy, Rhino objects as input values, preview switch."""

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import jsonschema
import pytest
from pydantic import ValidationError

from rhinomcp.tools._grasshopper_preview_policy import normalize_preview_policy

CONTRACTS = Path(__file__).resolve().parents[2] / "contracts" / "commands"
GUID = "12345678-1234-1234-1234-123456789012"
RHINO_CURVE = {"kind": "rhino_id", "id": GUID}


@pytest.mark.parametrize(
    "policy",
    [
        {"mode": "only", "targets": ["final"]},
        {"mode": "only", "targets": ["final"], "scope": ["a", "final"]},
        {"mode": "exclude", "targets": ["points"], "scope": "touched"},
        {"mode": "none", "scope": "document"},
        {"mode": "all", "graph_id": "g", "auto_disable": {"max_items": 200}},
        {"mode": "show", "targets": ["a"], "auto_disable": {"output_types": ["Point"]}},
    ],
)
@pytest.mark.parametrize("command", ["gh_build_graph", "gh_mutate_graph"])
def test_a_valid_policy_passes_the_tool_and_the_contract(command, policy):
    sent = normalize_preview_policy(policy)

    assert sent == policy
    contract = json.loads((CONTRACTS / f"{command}.json").read_text())
    jsonschema.validate(
        sent, {"$defs": contract["$defs"], "$ref": "#/$defs/preview_policy"}
    )


@pytest.mark.parametrize(
    "policy",
    [
        {"mode": "only"},
        {"mode": "exclude", "targets": []},
        {"mode": "all", "targets": ["a"]},
        {"mode": "only", "targets": ["a"], "scope": "everything"},
        {"mode": "show", "targets": ["a"], "scope": "everything"},
        {"mode": "none", "auto_disable": {"max_items": 0}},
        {"mode": "show", "targets": ["a"], "hide": True},
        {"targets": ["a"]},
    ],
)
@pytest.mark.parametrize("command", ["gh_build_graph", "gh_mutate_graph"])
def test_an_invalid_policy_is_refused_by_the_tool_and_the_contract(command, policy):
    with pytest.raises(ValidationError):
        normalize_preview_policy(policy)
    contract = json.loads((CONTRACTS / f"{command}.json").read_text())
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(
            policy, {"$defs": contract["$defs"], "$ref": "#/$defs/preview_policy"}
        )


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_the_tools_send_the_policy_and_the_preview_switch(mock_get_conn):
    from rhinomcp.tools.grasshopper_mutation import gh_mutate_graph
    from rhinomcp.tools.grasshopper_solution import gh_set_preview_enabled

    send = mock_get_conn.return_value.send_command = MagicMock(return_value={})

    gh_set_preview_enabled(ctx=None, enabled=False)
    assert send.call_args.args == ("gh_set_preview_enabled", {"enabled": False})

    policy = {"mode": "only", "targets": ["final"]}
    gh_mutate_graph(ctx=None, operations=[{"op": "recompute"}], preview_policy=policy)
    assert send.call_args.args[1]["preview_policy"] == policy


def _refused(command, params, version="0.5.4"):
    """The version check's error for these params, or None when they are sent."""
    from rhinomcp.server import RhinoConnection, UnsupportedCommandError

    connection = RhinoConnection(host="127.0.0.1", port=1)
    capabilities = {"version": version, "commands": [{"name": command}]}
    with patch.object(RhinoConnection, "_plugin_capabilities", lambda _: capabilities):
        try:
            connection._check_plugin_compatibility(command, params)
        except UnsupportedCommandError as error:
            return str(error)
    return None


@pytest.mark.parametrize(
    "command, params, name",
    [
        ("gh_mutate_graph", {"preview_policy": {"mode": "none"}}, "mode"),
        (
            "gh_build_graph",
            {"preview_policy": {"mode": "only", "targets": ["a"], "scope": "touched"}},
            "scope",
        ),
        (
            "gh_build_graph",
            {"preview_policy": {"mode": "show", "auto_disable": {"max_items": 5}}},
            "auto_disable",
        ),
        ("gh_set_parameter_value", {"value": RHINO_CURVE}, "value.kind"),
        ("gh_add_component", {"value": [RHINO_CURVE]}, "value.kind"),
        ("gh_build_graph", {"components": [{"value": RHINO_CURVE}]}, "value.kind"),
        (
            "gh_build_graph",
            {"values": [{"value": 1}, {"value": [RHINO_CURVE]}]},
            "value.kind",
        ),
        ("gh_mutate_graph", {"operations": [{"value": RHINO_CURVE}]}, "value.kind"),
    ],
)
def test_an_older_plugin_is_not_sent_what_it_does_not_know(command, params, name):
    assert name in _refused(command, params)
    assert _refused(command, params, version="0.5.5") is None


@pytest.mark.parametrize(
    "command, params",
    [
        ("gh_build_graph", {"preview_policy": {"mode": "hide", "targets": ["a"]}}),
        (
            "gh_mutate_graph",
            {"preview_policy": {"mode": "only", "targets": ["a"], "scope": ["a", "b"]}},
        ),
        ("gh_set_parameter_value", {"value": [[0, 0, 0], [1, 0, 0]]}),
        ("gh_set_parameter_value", {"value": {"origin": [0, 0, 5]}}),
    ],
)
def test_an_older_plugin_still_gets_what_it_already_understood(command, params):
    assert _refused(command, params) is None
