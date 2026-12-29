"""Tests for visibility, capture isolation and file safety wrappers."""

from unittest.mock import MagicMock, patch


@patch("rhinomcp.tools.get_context.get_rhino_connection")
def test_get_context_forward_include_hidden(mock_get_conn):
    from rhinomcp.tools.get_context import get_context
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {}; mock_get_conn.return_value = mock_conn
    get_context(ctx=None, include_hidden=True)
    mock_conn.send_command.assert_called_with("get_context", {"include_hidden": True})
    get_context(ctx=None)
    mock_conn.send_command.assert_called_with("get_context", {})


@patch("rhinomcp.tools.analyze_objects.get_rhino_connection")
def test_analyze_forward_include_hidden(mock_get_conn):
    from rhinomcp.tools.analyze_objects import analyze_objects
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {}; mock_get_conn.return_value = mock_conn
    analyze_objects(ctx=None, object_ids=["id1"], include_hidden=True)
    mock_conn.send_command.assert_called_with("analyze_objects", {"object_ids": ["id1"], "include_hidden": True})


@patch("rhinomcp.tools.capture_viewport.get_rhino_connection")
def test_capture_viewport_save_and_isolate(mock_get_conn):
    from rhinomcp.tools.capture_viewport import capture_viewport
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"image_data": "aGVsbG8=", "mime_type": "image/png", "return_image": True}
    mock_get_conn.return_value = mock_conn
    capture_viewport(ctx=None, save_to_path=r"C:\tmp\shot.png", overwrite=True, return_image=False, isolate_object_ids=["id1"])
    _, params = mock_conn.send_command.call_args[0]
    assert params["save_to_path"] == r"C:\tmp\shot.png"
    assert params["overwrite"] is True and params["return_image"] is False
    assert params["isolate_object_ids"] == ["id1"]


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_gh_capture_preview_isolate_and_save(mock_get_conn):
    from rhinomcp.tools.grasshopper_preview import gh_capture_preview
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"image_data": "aGVsbG8=", "return_image": False, "saved_path": r"C:\tmp\p.png"}
    mock_get_conn.return_value = mock_conn
    result = gh_capture_preview(ctx=None, save_to_path=r"C:\tmp\p.png", overwrite=True, return_image=False, isolate_targets=["c1"])
    _, params = mock_conn.send_command.call_args[0]
    assert params["isolate_targets"] == ["c1"]
    assert params["save_to_path"] == r"C:\tmp\p.png"
    assert len(result) == 1
