"""MCP-layer shape and validation for gh_build_graph value targets."""

from unittest.mock import MagicMock, patch

import pytest

import rhinomcp


@pytest.mark.asyncio
async def test_build_graph_values_shape_is_visible_to_mcp_clients():
    tools = await rhinomcp.mcp.list_tools()
    tool = next(t for t in tools if t.name == "gh_build_graph")
    schema = tool.input_schema
    assert schema is not None
    value = schema["$defs"]["ValueUpdate"]
    assert set(value["required"]) == {"target", "value"}
    assert value.get("additionalProperties") is False
    properties = value["properties"]
    for key in (
        "target",
        "value",
        "input_name",
        "input_index",
        "min",
        "max",
        "decimals",
    ):
        assert key in properties
        assert properties[key].get("description")
    assert properties["input_index"].get("minimum") == 0
    assert properties["decimals"].get("minimum") == 0
    assert properties["decimals"].get("maximum") == 12


@pytest.mark.asyncio
async def test_build_graph_values_missing_target_is_rejected_before_plugin():
    with pytest.raises(Exception, match=r"values\.0\.target"):
        await rhinomcp.mcp.call_tool(
            "gh_build_graph",
            {
                "components": [{"alias": "div", "component_name": "Division"}],
                "values": [{"alias": "div", "value": 2.0}],
            },
        )


@pytest.mark.asyncio
async def test_build_graph_values_wrong_nested_index_key_is_rejected_before_plugin():
    with pytest.raises(Exception, match=r"values\.0\.target_input_index"):
        await rhinomcp.mcp.call_tool(
            "gh_build_graph",
            {
                "components": [{"alias": "div", "component_name": "Division"}],
                "values": [{"target": "div", "value": 2.0, "target_input_index": 0}],
            },
        )


@pytest.mark.asyncio
async def test_build_graph_null_value_is_rejected_before_plugin():
    with pytest.raises(Exception, match=r"values\.0\.value"):
        await rhinomcp.mcp.call_tool(
            "gh_build_graph",
            {
                "components": [{"alias": "div", "component_name": "Division"}],
                "values": [{"target": "div", "value": None}],
            },
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("value", [3, 2.5, True, "text", [1, 2], {"x": 1}])
async def test_build_graph_values_reach_the_plugin_unchanged(value):
    conn = MagicMock()
    conn.send_command.return_value = {"success": True}
    with patch(
        "rhinomcp.tools._grasshopper_common.get_rhino_connection", return_value=conn
    ):
        await rhinomcp.mcp.call_tool(
            "gh_build_graph",
            {
                "components": [{"alias": "div", "component_name": "Division"}],
                "values": [{"target": "div", "value": value, "input_name": "B"}],
            },
        )
    sent = conn.send_command.call_args[0][1]["values"]
    assert sent == [{"target": "div", "value": value, "input_name": "B"}]
    assert type(sent[0]["value"]) is type(value)
