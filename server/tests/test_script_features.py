"""Tests for script diagnostics, rollback option, features and connection diagnostics."""

from unittest.mock import MagicMock, patch
import pytest


def test_features_registry_roundtrip_and_validation(tmp_path, monkeypatch):
    from rhinomcp.tools import features
    monkeypatch.setattr(features, "_features_root", lambda: tmp_path / "features")
    schema = {"type": "object", "properties": {"radius": {"type": "number", "exclusiveMinimum": 0}}, "required": ["radius"]}
    result = features.save_feature(ctx=None, name="circle_demo", parameters_schema=schema, script='var r = parameters["radius"].ToObject<double>();', description="demo")
    assert result["success"] is True
    listed = features.list_features(ctx=None)
    assert [f["name"] for f in listed["features"]] == ["circle_demo"]
    assert "parameters" in features.get_feature(ctx=None, name="circle_demo")["script"]
    with pytest.raises(Exception):
        features.save_feature(ctx=None, name="../bad", parameters_schema=schema, script="x")
    with pytest.raises(Exception):
        features.save_feature(ctx=None, name="circle_demo", parameters_schema=schema, script="x", overwrite=False)
    with pytest.raises(Exception):
        features.run_feature(ctx=None, name="circle_demo", parameters={})


@patch("rhinomcp.tools.features.get_rhino_connection")
def test_run_feature_executes_with_parameters(mock_get_conn, tmp_path, monkeypatch):
    from rhinomcp.tools import features
    monkeypatch.setattr(features, "_features_root", lambda: tmp_path / "features")
    features.save_feature(ctx=None, name="f1", parameters_schema={"type": "object", "properties": {"x": {"type": "number"}}, "required": ["x"]}, script="output.AppendLine(parameters[\"x\"].ToString());")
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {"success": True, "output": "2\r\n"}; mock_get_conn.return_value = mock_conn
    res = features.run_feature(ctx=None, name="f1", parameters={"x": 2}, rollback_on_error=True)
    assert res["feature"]["name"] == "f1"
    cmd, payload = mock_conn.send_command.call_args[0]
    assert cmd == "execute_rhinocommon_csharp_code" and payload["parameters"] == {"x": 2} and payload["rollback_on_error"] is True
    features.delete_feature(ctx=None, name="f1")


@patch("rhinomcp.tools.execute_rhinocommon_csharp_code.get_rhino_connection")
def test_script_wrapper_validate_and_rollback(mock_get_conn):
    from rhinomcp.tools.execute_rhinocommon_csharp_code import execute_rhinocommon_csharp_code
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {"success": True}; mock_get_conn.return_value = mock_conn
    execute_rhinocommon_csharp_code(ctx=None, code="output.AppendLine(1);", validate_only=True, rollback_on_error=True, parameters={"a": 1})
    _, payload = mock_conn.send_command.call_args[0]
    assert payload["validate_only"] is True and payload["rollback_on_error"] is True and payload["parameters"] == {"a": 1}


def test_connection_diagnostics_tool_exists():
    import asyncio, rhinomcp
    names = {t.name for t in asyncio.run(rhinomcp.mcp.list_tools())}
    assert "get_connection_diagnostics" in names
