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
    """Run a Grasshopper solution and report runtime warnings/errors."""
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
    title="Switch Grasshopper preview",
    annotations=ToolAnnotations(
        title="Switch Grasshopper preview",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_set_preview_enabled(
    ctx: Context,
    enabled: bool,
) -> Dict[str, Any]:
    """Switch the preview of the whole Grasshopper definition on or off.

    Switch it off before a heavy solve, so Rhino does not draw every step, and
    on again to get the previous mode back. Per-object preview settings and
    outputs stay as they are; use preview_policy to choose single objects.
    """
    return send_grasshopper_command("gh_set_preview_enabled", {"enabled": enabled})
