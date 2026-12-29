"""Planar counterbored hole cutting for a closed Brep body."""

from typing import Any, Dict, List, Optional, Union
from mcp.types import ToolAnnotations
from mcp.server.mcpserver import Context

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Cut planar holes and counterbores",
    annotations=ToolAnnotations(title="Cut planar holes and counterbores", read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
def cut_holes(
    ctx: Context,
    body_id: str,
    origin: List[float],
    normal: List[float],
    holes: List[Dict[str, Any]],
    delete_sources: bool = True,
    name: Optional[str] = None,
) -> Dict[str, Any]:
    """Cut through, blind and counterbored holes into a closed Brep in one atomic call.

    body_id must be a closed solid. origin is a point on the entry face and
    normal is the outward face normal; hole x/y are measured in the plane
    perpendicular to normal (plane X axis follows Rhino's Plane(origin, normal)).
    Each hole is {x, y, diameter, depth} where depth is a positive number or
    "through"; optional counterbore_diameter/counterbore_depth add a flat seat.
    The body is pre-validated in memory and one boolean difference runs; a
    failed result leaves the document unchanged. Returns id, holes, volume and
    removed_volume. For a batch edit with one undo step keep delete_sources=True.
    """
    params: Dict[str, Any] = {
        "body_id": body_id,
        "origin": origin,
        "normal": normal,
        "holes": holes,
        "delete_sources": delete_sources,
    }
    if name:
        params["name"] = name
    return send_grasshopper_command("cut_holes", params)
