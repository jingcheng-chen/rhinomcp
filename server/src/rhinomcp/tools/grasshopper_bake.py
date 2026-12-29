"""Bake solved Grasshopper outputs into the active Rhino document."""

from typing import Any, Dict, List, Optional
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Bake Grasshopper output",
    annotations=ToolAnnotations(
        title="Bake Grasshopper output",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_bake(
    ctx: Context,
    instance_id: str,
    layer: str,
    output_name: Optional[str] = None,
    output_index: int = 0,
    name: Optional[str] = None,
    color: Optional[List[int]] = None,
    recompute: bool = False,
) -> Dict[str, Any]:
    """Bake one solved Grasshopper output (single value, list or data tree) to Rhino.

    Select the component by instance_id and the output by output_name (preferred)
    or output_index. layer must be an existing layer name or full path; create it
    with create_layer first. The call defaults to no recompute; if the output has
    no data, run gh_run_solution or pass recompute=true. All output items are
    validated before anything is added; on failure the call removes its own
    partial additions. Returns bake_id, created_ids, baked_count and source info.
    This is one undo step in Rhino and writes provenance user strings on objects.
    """
    params: Dict[str, Any] = {
        "instance_id": instance_id,
        "layer": layer,
        "output_index": output_index,
        "recompute": recompute,
    }
    if output_name:
        params["output_name"] = output_name
    if name:
        params["name"] = name
    if color is not None:
        params["color"] = color
    return send_grasshopper_command("gh_bake", params)
