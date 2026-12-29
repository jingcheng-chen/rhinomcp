"""Async Grasshopper solve jobs and recovery tools."""

from typing import Any, Dict, List, Optional
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Solve Grasshopper graph asynchronously",
    annotations=ToolAnnotations(title="Solve Grasshopper graph asynchronously", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_solve_async(ctx: Context, request_id: Optional[str] = None, allow_expensive: bool = False, budget_ms: Optional[int] = None) -> Dict[str, Any]:
    """Submit an isolated background solve of the active Grasshopper graph.

    Returns job_id and poll_after_ms immediately. The plugin clones the active
    definition, disables preview on the clone, and solves it in a background
    task; the result is a sandbox check (committed=false) and never mutates the
    active canvas. High-risk graphs (from gh_assess_solution) require
    allow_expensive=true. Poll gh_get_solve_status; cancel with gh_cancel_solve.
    """
    params: Dict[str, Any] = {}
    if request_id:
        params["request_id"] = request_id
    if allow_expensive:
        params["allow_expensive"] = True
    if budget_ms is not None:
        params["budget_ms"] = budget_ms
    return send_grasshopper_command("gh_solve_async", params)


@mcp.tool(
    title="Get Grasshopper solve job status",
    annotations=ToolAnnotations(title="Get Grasshopper solve job status", read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def gh_get_solve_status(ctx: Context, job_id: str) -> Dict[str, Any]:
    """Read state, elapsed_ms, cancel_requested, worker_stopped and summary of a solve job."""
    return send_grasshopper_command("gh_get_solve_status", {"job_id": job_id})


@mcp.tool(
    title="Cancel Grasshopper solve job",
    annotations=ToolAnnotations(title="Cancel Grasshopper solve job", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_cancel_solve(ctx: Context, job_id: str) -> Dict[str, Any]:
    """Request cancellation of a solve job. A component already inside ComputeData may still finish; check worker_stopped/state."""
    return send_grasshopper_command("gh_cancel_solve", {"job_id": job_id})


@mcp.tool(
    title="List Grasshopper solve jobs",
    annotations=ToolAnnotations(title="List Grasshopper solve jobs", read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def gh_list_jobs(ctx: Context) -> Dict[str, Any]:
    """List solve jobs in the current Rhino plugin session."""
    return send_grasshopper_command("gh_list_jobs", {})


@mcp.tool(
    title="Commit Grasshopper solve job",
    annotations=ToolAnnotations(title="Commit Grasshopper solve job", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_commit_job(ctx: Context, job_id: str) -> Dict[str, Any]:
    """Commit a successful, non-cancelled, non-timed-out solve job to the active GH document.

    The plugin verifies the active document id/fingerprint still matches submission
    (stale jobs are refused), then re-solves the active document on the UI thread
    (Refreshing parameters/outputs) and marks committed=true. Cancelled, timed out or
    failed jobs can never be committed.
    """
    return send_grasshopper_command("gh_commit_job", {"job_id": job_id})
