"""Grasshopper document and canvas inspection tools."""

from typing import Any, Dict

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Create Grasshopper document",
    annotations=ToolAnnotations(
        title="Create Grasshopper document",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_create_document(
    ctx: Context,
    new_if_missing: bool = True,
    make_active: bool = True,
    open_canvas: bool = True,
) -> Dict[str, Any]:
    """Create or activate a Grasshopper document for subsequent canvas commands."""
    return send_grasshopper_command(
        "gh_create_document",
        {
            "new_if_missing": new_if_missing,
            "make_active": make_active,
            "open_canvas": open_canvas,
        },
    )


@mcp.tool(
    title="Get Grasshopper document info",
    annotations=ToolAnnotations(
        title="Get Grasshopper document info",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_get_document_info(ctx: Context) -> Dict[str, Any]:
    """Get information about the active Grasshopper document."""
    return send_grasshopper_command("gh_get_document_info", {})


@mcp.tool(
    title="Get Grasshopper canvas state",
    annotations=ToolAnnotations(
        title="Get Grasshopper canvas state",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_get_canvas_state(
    ctx: Context,
    include_connections: bool = True,
    include_values: bool = False,
    max_items: int = 20,
) -> Dict[str, Any]:
    """Return a structured snapshot of the active Grasshopper canvas."""
    return send_grasshopper_command(
        "gh_get_canvas_state",
        {
            "include_connections": include_connections,
            "include_values": include_values,
            "max_items": max_items,
        },
    )


@mcp.tool(
    title="Save Grasshopper definition copy",
    annotations=ToolAnnotations(
        title="Save Grasshopper definition copy",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def gh_save_document(
    ctx: Context,
    path: str,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Save a copy of the active Grasshopper definition to a .gh file and verify it.

    path is an absolute path on the machine Rhino runs on, in a folder that
    exists. An existing file is kept and the call refused, unless overwrite is
    true. This is "save a copy": the open definition keeps its own path and its
    unsaved changes. Returns path, overwritten, file_size_bytes and object_count.
    """
    params: Dict[str, Any] = {"path": path}
    if overwrite:
        params["overwrite"] = True
    return send_grasshopper_command("gh_save_document", params)
