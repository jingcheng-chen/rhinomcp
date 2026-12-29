"""Tests for Grasshopper authoring ergonomics (preview policy, summaries, geometry input)."""

from unittest.mock import MagicMock, patch
import pytest


@pytest.mark.asyncio
async def test_preview_policy_schema_exposed():
    import rhinomcp
    tools = {t.name: t for t in await rhinomcp.mcp.list_tools()}
    for name in ("gh_build_graph", "gh_mutate_graph"):
        props = tools[name].input_schema["properties"]
        assert "preview_policy" in props
        defs = tools[name].input_schema.get("$defs", {})
        assert "only_targets" in str(defs)
        assert "auto_disable" in str(defs)
    assert "gh_set_preview_enabled" in tools


def test_preview_policy_validation_and_legacy():
    from rhinomcp.tools.grasshopper_preview_policy import PreviewPolicy, normalize_preview_policy
    assert normalize_preview_policy({"mode":"only_targets","targets":["final"]})["mode"] == "only_targets"
    assert normalize_preview_policy({"mode":"exclude","targets":["pts"],"scope":"touched"})["scope"] == "touched"
    with pytest.raises(Exception):
        PreviewPolicy.model_validate({"mode":"only_targets"})
    with pytest.raises(Exception):
        PreviewPolicy.model_validate({"mode":"all","targets":["x"]})
    with pytest.raises(Exception):
        PreviewPolicy.model_validate({"mode":"show","targets":["x"],"bogus":1})


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_preview_toggle_and_mutation_policy_forwarding(mock_get_conn):
    from rhinomcp.tools.grasshopper_solution import gh_set_preview_enabled
    from rhinomcp.tools.grasshopper_mutation import gh_mutate_graph
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {"success": True}; mock_get_conn.return_value = mock_conn
    gh_set_preview_enabled(ctx=None, enabled=False)
    mock_conn.send_command.assert_called_with("gh_set_preview_enabled", {"enabled": False})
    gh_mutate_graph(ctx=None, graph_id="g", operations=[], preview_policy={"mode":"only_targets","targets":["final"]})
    sent = mock_conn.send_command.call_args[0][1]
    assert sent["preview_policy"] == {"mode":"only_targets","targets":["final"]}


def test_preview_policy_contract_enum():
    import json
    from pathlib import Path
    root = Path(__file__).resolve().parents[2] / "contracts"
    for name in ("gh_build_graph.json","gh_mutate_graph.json"):
        data = json.loads((root / "commands" / name).read_text(encoding="utf-8"))
        modes = data["$defs"]["preview_policy"]["properties"]["mode"]["enum"]
        assert {"only_targets","exclude","all","none"}.issubset(modes)
