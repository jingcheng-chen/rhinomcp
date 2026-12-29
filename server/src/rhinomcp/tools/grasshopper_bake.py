"""Bake Grasshopper outputs into the Rhino document."""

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
    layer: str,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
    output_index: int = 0,
    output_name: Optional[str] = None,
    name: Optional[str] = None,
    color: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Add what one Grasshopper output holds to the Rhino document, as one undo step.

    Select the component by instance_id or nickname, and its output by
    output_name or else output_index (default 0). Every item of the data tree
    becomes an object, and a group becomes its members. Null and invalid items
    are skipped and counted. Baked
    objects are copies: they do not follow later changes to the definition, and
    baking again adds them again.

    - layer: name or full path of an existing layer.
    - name: object name, by default the component's nickname. With more than one
      item the tree path and index are appended, for example "Rib {0;2}[5]".
    - color: optional [r, g, b]; by default objects take the layer's color.

    Returns bake_id, baked_count, skipped_count and created_ids (at most 200).
    select_objects with {"rhinomcp.gh.bake_id": [bake_id]} selects all of them.
    """
    params: Dict[str, Any] = {"layer": layer}
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    if output_name:
        params["output_name"] = output_name
    else:
        params["output_index"] = output_index
    if name:
        params["name"] = name
    if color is not None:
        params["color"] = color
    return send_grasshopper_command("gh_bake", params)
