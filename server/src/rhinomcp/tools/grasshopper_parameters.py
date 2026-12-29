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

    For several edits at once use gh_mutate_graph with op "set".

    Select the input by input_name or by input_index. input_name matches the
    input's name or nickname; the nickname argument selects the component. When
    input_name is given it takes precedence and input_index is not sent;
    otherwise input_index selects the input (default 0).

    value is a number, boolean, text, point, vector or plane. A Curve, Brep,
    Surface, Mesh or Geometry input takes Rhino objects: {"kind": "rhino_id",
    "id": "<guid>"} or a list of them. Their geometry is copied, so a later
    change to the object does not reach the definition.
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
    """Read structured data from a Grasshopper output parameter.

    Select the output by output_name or by output_index. When output_name is
    given it takes precedence and output_index is not sent; otherwise
    output_index selects the output (default 0).

    The first 10 geometry items carry checks: bbox and is_valid, plus volume and
    naked edges for a Brep, area for a surface, planarity and degree for a
    curve. Later items carry the short form only.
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
