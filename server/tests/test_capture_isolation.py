"""Isolation in captures, and visibility edits through modify_object."""

import base64
import socket
from unittest.mock import MagicMock, patch

import pytest

from rhinomcp.server import PARAMS_SINCE, RhinoConnection, UnsupportedCommandError
from tests.mock_rhino_server import MockRhinoServer

PNG = base64.b64encode(b"png").decode("ascii")


@pytest.fixture(params=["0.5.5"])
def connection(request):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    server = MockRhinoServer(port=port, plugin_version=request.param)
    server.start()
    conn = RhinoConnection(host="127.0.0.1", port=port)
    try:
        yield conn
    finally:
        conn.disconnect()
        server.stop()


def _box(conn, name):
    return conn.send_command(
        "create_object",
        {"type": "BOX", "name": name, "params": {"width": 1, "length": 1, "height": 1}},
    )["id"]


@pytest.mark.parametrize(
    "arguments,expected",
    [
        ({}, None),
        ({"isolate_object_ids": ["a"]}, ["a"]),
    ],
)
def test_capture_viewport_forwards_isolation_only_when_used(arguments, expected):
    from rhinomcp.tools.capture_viewport import capture_viewport

    conn = MagicMock()
    conn.send_command.return_value = {"image_data": PNG, "mime_type": "image/png"}
    with patch(
        "rhinomcp.tools.capture_viewport.get_rhino_connection", return_value=conn
    ):
        capture_viewport(ctx=None, **arguments)
    assert conn.send_command.call_args.args[1].get("isolate_object_ids") == expected


def test_gh_capture_preview_forwards_isolation_only_when_used():
    from rhinomcp.tools.grasshopper_preview import gh_capture_preview

    conn = MagicMock()
    conn.send_command.return_value = {"image_data": PNG}
    with patch(
        "rhinomcp.tools._grasshopper_common.get_rhino_connection", return_value=conn
    ):
        gh_capture_preview(ctx=None)
        assert "isolate" not in conn.send_command.call_args.args[1]
        gh_capture_preview(ctx=None, targets=["roof"], isolate=True)
        assert conn.send_command.call_args.args[1]["isolate"] is True


def test_params_since_covers_the_new_parameters():
    assert PARAMS_SINCE["capture_viewport"]["isolate_object_ids"] == ("0.5.5", None)
    assert PARAMS_SINCE["gh_capture_preview"]["isolate"] == ("0.5.5", False)
    assert PARAMS_SINCE["modify_object"]["visible"] == ("0.5.5", None)
    assert PARAMS_SINCE["modify_objects"]["objects.visible"] == ("0.5.5", None)


@pytest.mark.parametrize("connection", ["0.5.4"], indirect=True)
def test_older_plugin_is_refused_instead_of_ignoring_visible(connection):
    """It would leave the object in sight and report success."""
    box = _box(connection, "A")
    with pytest.raises(UnsupportedCommandError, match="needs plugin 0.5.5"):
        connection.send_command("modify_object", {"id": box, "visible": False})
    with pytest.raises(UnsupportedCommandError, match="needs plugin 0.5.5"):
        connection.send_command(
            "modify_objects", {"objects": [{"id": box, "visible": False}]}
        )


def test_isolated_capture_counts_only_the_isolated_objects(connection):
    first, _ = _box(connection, "A"), _box(connection, "B")
    everything = connection.send_command("capture_viewport", {})
    alone = connection.send_command("capture_viewport", {"isolate_object_ids": [first]})
    assert (everything["visible_object_count"], alone["visible_object_count"]) == (2, 1)
    assert alone["total_object_count"] == 2


def test_hidden_objects_leave_the_count_and_show_up_as_hidden(connection):
    first, _ = _box(connection, "A"), _box(connection, "B")
    connection.send_command("modify_object", {"id": first, "visible": False})
    for command in ("get_context", "get_document_summary"):
        answer = connection.send_command(command, {})
        assert (answer["object_count"], answer["hidden_object_count"]) == (1, 1)
