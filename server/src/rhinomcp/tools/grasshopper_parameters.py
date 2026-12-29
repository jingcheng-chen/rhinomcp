"""Grasshopper parameter value tools."""

from typing import Any, Dict, Optional

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import JsonValue, send_grasshopper_command


@mcp.tool(
    title="Set Grasshopper parameter",
    annotations=ToolAnnotations(
        title="Set Grasshopper parameter",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_set_parameter_value(
    ctx: Context,
    value: JsonValue,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
    input_index: int = 0,
    input_name: Optional[str] = None,
    min: Optional[float] = None,
    max: Optional[float] = None,
    decimals: Optional[int] = None,
) -> Dict[str, Any]:
    """Set one Grasshopper slider, toggle, panel, value list or component input.

    Use this shorter tool for a single scalar/control edit when you do not need
    a multi-edit transaction (use gh_mutate_graph op='set' for transactional or
    batched edits). Select the component by instance_id or nickname; select its
    input by input_name or input_index. When input_name is given it takes
    precedence and input_index is not sent. Supported values: numbers, integers,
    booleans, strings, points, vectors and planes. Curve/Mesh/Brep/Surface
    geometry is not accepted by this version.
    """
    params: Dict[str, Any] = {"value": value}
    if input_name:
        params["input_name"] = input_name
    else:
        params["input_index"] = input_index
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    if min is not None:
        params["min"] = min
    if max is not None:
        params["max"] = max
    if decimals is not None:
        params["decimals"] = decimals
    return send_grasshopper_command("gh_set_parameter_value", params)


@mcp.tool(
    title="Get Grasshopper parameter",
    annotations=ToolAnnotations(
        title="Get Grasshopper parameter",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_get_parameter_value(
    ctx: Context,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
    output_index: int = 0,
    output_name: Optional[str] = None,
    max_items: int = 100,
) -> Dict[str, Any]:
    """Read output data from a Grasshopper component for verification.

    Select the component by instance_id or nickname and the output by
    output_name or output_index (output_name wins when given). Geometry values
    include compact summaries (Brep validity/solid/face/edge/volume/bounding
    box; Curve closure/periodicity/degree/length); use grashopper_result
    fields as a quick acceptance check, then bake or use analyze_objects when
    full document metrics are needed. max_items caps returned items.
    """
    params: Dict[str, Any] = {"max_items": max_items}
    if output_name:
        params["output_name"] = output_name
    else:
        params["output_index"] = output_index
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    return send_grasshopper_command("gh_get_parameter_value", params)
