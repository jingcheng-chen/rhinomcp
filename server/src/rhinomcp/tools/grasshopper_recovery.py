"""Grasshopper draft recovery, open and close canvas tools."""

from typing import Any, Dict, Optional
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="List Grasshopper recovery drafts",
    annotations=ToolAnnotations(title="List Grasshopper recovery drafts", read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def gh_list_recovery_drafts(ctx: Context) -> Dict[str, Any]:
    """List auto-saved Grasshopper recovery drafts written before/after solves."""
    return send_grasshopper_command("gh_list_recovery_drafts", {})


@mcp.tool(
    title="Restore Grasshopper recovery draft",
    annotations=ToolAnnotations(title="Restore Grasshopper recovery draft", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_restore_recovery_draft(ctx: Context, draft_id: str) -> Dict[str, Any]:
    """Open a recovery draft as a new Grasshopper document without overwriting source files."""
    return send_grasshopper_command("gh_restore_recovery_draft", {"draft_id": draft_id})


@mcp.tool(
    title="Open Grasshopper document",
    annotations=ToolAnnotations(title="Open Grasshopper document", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_open_document(ctx: Context, path: str) -> Dict[str, Any]:
    """Open an existing .gh file as a new DocumentServer document."""
    return send_grasshopper_command("gh_open_document", {"path": path})


@mcp.tool(
    title="Close Grasshopper canvas window",
    annotations=ToolAnnotations(title="Close Grasshopper canvas window", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def gh_close_canvas(ctx: Context, force: bool = False) -> Dict[str, Any]:
    """Close the Grasshopper editor window; documents stay in DocumentServer. Refuses modified docs unless force=true."""
    return send_grasshopper_command("gh_close_canvas", {"force": force})
