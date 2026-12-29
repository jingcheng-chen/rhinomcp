"""gh_bake and gh_save_document: what the tools send, and how the server waits."""

from unittest.mock import MagicMock, patch

import pytest

import rhinomcp.server as srv
from rhinomcp.tools.grasshopper_bake import gh_bake
from rhinomcp.tools.grasshopper_document import gh_save_document


@pytest.fixture
def sent():
    conn = MagicMock()
    with patch(
        "rhinomcp.tools._grasshopper_common.get_rhino_connection", return_value=conn
    ):
        yield lambda: conn.send_command.call_args.args


def test_bake_sends_the_index_only_without_a_name(sent):
    """The plugin looks at output_index first, so sending both ignores the name."""
    gh_bake(ctx=None, instance_id="id", layer="Ribs", output_name="Curves")
    assert sent() == (
        "gh_bake",
        {"layer": "Ribs", "instance_id": "id", "output_name": "Curves"},
    )
    gh_bake(ctx=None, nickname="Rib", layer="Ribs", output_index=2)
    assert sent()[1] == {"layer": "Ribs", "nickname": "Rib", "output_index": 2}


def test_bake_forwards_name_and_color(sent):
    gh_bake(ctx=None, nickname="Rib", layer="Ribs", name="R", color=[0, 0, 0])
    assert sent()[1]["name"] == "R"
    assert sent()[1]["color"] == [0, 0, 0]


def test_save_sends_overwrite_only_when_asked(sent):
    gh_save_document(ctx=None, path="/models/a.gh")
    assert sent() == ("gh_save_document", {"path": "/models/a.gh"})
    gh_save_document(ctx=None, path="/models/a.gh", overwrite=True)
    assert sent()[1] == {"path": "/models/a.gh", "overwrite": True}


@pytest.mark.parametrize("command", ["gh_bake", "gh_save_document"])
def test_both_are_new_commands_that_may_take_long(command, monkeypatch):
    monkeypatch.setattr(srv, "RHINO_TIMEOUT", 15.0)
    assert srv.COMMANDS_SINCE[command] == "0.5.5"
    assert srv.response_timeout(command) == 60.0
    # Repeating either on its own could add objects twice or refuse its own file.
    assert command not in srv.READONLY_RETRY_COMMANDS


def test_a_timed_out_save_does_not_point_at_the_last_change_result():
    save = srv.timeout_guidance("gh_save_document", can_recover=True)
    assert "Repeat the same call without overwrite" in save
    bake = srv.timeout_guidance("gh_bake", can_recover=True)
    assert "Call get_last_change_result" in bake
