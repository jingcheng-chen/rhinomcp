"""Grasshopper solution control tools."""

from typing import Any, Dict, List, Optional
from mcp.types import ToolAnnotations

from mcp.server.mcpserver import Context

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Run Grasshopper solution",
    annotations=ToolAnnotations(
        title="Run Grasshopper solution",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_run_solution(
    ctx: Context,
    expire_all: bool = False,
) -> Dict[str, Any]:
    """Run the active Grasshopper solution and report runtime warnings/errors.\n\n    Use this after editing a graph when recompute was deferred or when you want\n    to recheck outputs. For a long solving graph, prefer the async job tool when\n    available rather than relying on the synchronous wait.\n    """
    return send_grasshopper_command("gh_run_solution", {"expire_all": expire_all})


@mcp.tool(
    title="Expire Grasshopper solution",
    annotations=ToolAnnotations(
        title="Expire Grasshopper solution",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_expire_solution(
    ctx: Context,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
    component_ids: Optional[List[str]] = None,
    expire_downstream: bool = True,
    recompute: bool = False,
) -> Dict[str, Any]:
    """Expire the whole Grasshopper solution or selected components."""
    params: Dict[str, Any] = {
        "expire_downstream": expire_downstream,
        "recompute": recompute,
    }
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    if component_ids:
        params["component_ids"] = component_ids
    return send_grasshopper_command("gh_expire_solution", params)


@mcp.tool(
    title="Enable or disable Grasshopper document preview",
    annotations=ToolAnnotations(
        title="Enable or disable Grasshopper document preview",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_set_preview_enabled(
    ctx: Context,
    enabled: bool,
) -> Dict[str, Any]:
    """Toggle the Grasshopper document-level live preview.

    This is the master switch for every preview object in the active document;
    it does not change object-level Hidden flags, solve data, or baked geometry.
    Disable it before large solves to reduce Rhino viewport load, then enable it
    again to restore the previous preview mode. Use gh_bake for persistent
    Rhino geometry.
    """
    return send_grasshopper_command("gh_set_preview_enabled", {"enabled": enabled})
