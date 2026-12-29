"""Tests for GH persistence, recovery, assessment and async jobs."""

from unittest.mock import MagicMock, patch
import pytest


@pytest.mark.asyncio
async def test_persistence_and_jobs_tools_listed():
    import rhinomcp
    names = {t.name for t in await rhinomcp.mcp.list_tools()}
    for name in [
        "gh_save_document", "gh_bake", "gh_assess_solution", "gh_solve_async",
        "gh_get_solve_status", "gh_cancel_solve", "gh_commit_job", "gh_list_jobs",
        "gh_list_recovery_drafts", "gh_restore_recovery_draft", "gh_open_document", "gh_close_canvas",
    ]:
        assert name in names


@patch("rhinomcp.tools._grasshopper_common.get_rhino_connection")
def test_save_bake_recovery_and_jobs_forward(mock_get_conn):
    from rhinomcp.tools.grasshopper_document import gh_save_document
    from rhinomcp.tools.grasshopper_bake import gh_bake
    from rhinomcp.tools.grasshopper_recovery import gh_list_recovery_drafts, gh_restore_recovery_draft, gh_open_document, gh_close_canvas
    from rhinomcp.tools.grasshopper_jobs import gh_solve_async, gh_get_solve_status, gh_cancel_solve, gh_commit_job, gh_list_jobs
    from rhinomcp.tools.grasshopper_assessment import gh_assess_solution
    mock_conn = MagicMock(); mock_conn.send_command.return_value = {"success": True}; mock_get_conn.return_value = mock_conn
    gh_save_document(ctx=None, path=r"C:\tmp\g.gh", overwrite=True)
    mock_conn.send_command.assert_called_with("gh_save_document", {"path": r"C:\tmp\g.gh", "overwrite": True})
    gh_bake(ctx=None, instance_id="id1", layer="Layer 01", output_name="C", name="baked", color=[1,2,3])
    cmd, params = mock_conn.send_command.call_args[0]
    assert cmd == "gh_bake" and params["output_name"] == "C"
    gh_assess_solution(ctx=None); mock_conn.send_command.assert_called_with("gh_assess_solution", {})
    gh_solve_async(ctx=None, request_id="r1", budget_ms=500)
    mock_conn.send_command.assert_called_with("gh_solve_async", {"request_id": "r1", "budget_ms": 500})
    gh_get_solve_status(ctx=None, job_id="j1"); mock_conn.send_command.assert_called_with("gh_get_solve_status", {"job_id": "j1"})
    gh_cancel_solve(ctx=None, job_id="j1"); mock_conn.send_command.assert_called_with("gh_cancel_solve", {"job_id": "j1"})
    gh_commit_job(ctx=None, job_id="j1"); mock_conn.send_command.assert_called_with("gh_commit_job", {"job_id": "j1"})
    gh_list_jobs(ctx=None); mock_conn.send_command.assert_called_with("gh_list_jobs", {})
    gh_list_recovery_drafts(ctx=None); mock_conn.send_command.assert_called_with("gh_list_recovery_drafts", {})
    gh_restore_recovery_draft(ctx=None, draft_id="d1"); mock_conn.send_command.assert_called_with("gh_restore_recovery_draft", {"draft_id": "d1"})
    gh_open_document(ctx=None, path=r"C:\tmp\g.gh"); mock_conn.send_command.assert_called_with("gh_open_document", {"path": r"C:\tmp\g.gh"})
    gh_close_canvas(ctx=None, force=True); mock_conn.send_command.assert_called_with("gh_close_canvas", {"force": True})
