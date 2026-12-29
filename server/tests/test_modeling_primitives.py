"""Tests for modeling primitives (loft cap, cut_holes, fillet/chamfer, measure_geometry)."""

from unittest.mock import MagicMock, patch


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_cut_holes_forwards_params(mock_get_conn):
    from rhinomcp.tools.cut_holes import cut_holes
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"success": True}
    mock_get_conn.return_value = mock_conn
    cut_holes(ctx=None, body_id="id1", origin=[0, 0, 10], normal=[0, 0, 1], holes=[{"x": 1, "y": 2, "diameter": 5, "depth": "through"}])
    cmd, params = mock_conn.send_command.call_args[0]
    assert cmd == "cut_holes"
    assert params["body_id"] == "id1" and params["holes"][0]["depth"] == "through"


@patch("rhinomcp.tools.measure_geometry.get_rhino_connection")
def test_measure_geometry_forwards_modes(mock_get_conn):
    from rhinomcp.tools.measure_geometry import measure_geometry
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"hit": True}
    mock_get_conn.return_value = mock_conn
    measure_geometry(ctx=None, mode="ray", object_id="id1", origin=[0, 0, 10], direction=[0, 0, -1])
    cmd, params = mock_conn.send_command.call_args[0]
    assert cmd == "measure_geometry" and params["mode"] == "ray"


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_fillet_and_chamfer_forward(mock_get_conn):
    from rhinomcp.tools.edge_finishing import fillet_edges, chamfer_edges
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"success": True}
    mock_get_conn.return_value = mock_conn
    fillet_edges(ctx=None, object_id="id1", radius=2, edge_indices=[0, 1])
    mock_conn.send_command.assert_called_with("fillet_edges", {"object_id": "id1", "radius": 2, "delete_sources": True, "edge_indices": [0, 1]})
    chamfer_edges(ctx=None, object_id="id1", radius=1)
    mock_conn.send_command.assert_called_with("chamfer_edges", {"object_id": "id1", "radius": 1, "delete_sources": True})


@patch("rhinomcp.tools.advanced_geometry.get_rhino_connection")
def test_loft_forwards_cap_planar_ends(mock_get_conn):
    from rhinomcp.tools.advanced_geometry import loft
    mock_conn = MagicMock()
    mock_conn.send_command.return_value = {"result_ids": ["id"], "results": [], "message": "ok"}
    mock_get_conn.return_value = mock_conn
    loft(ctx=None, curve_ids=["a", "b"], cap_planar_ends=True)
    _, params = mock_conn.send_command.call_args[0]
    assert params["cap_planar_ends"] is True
