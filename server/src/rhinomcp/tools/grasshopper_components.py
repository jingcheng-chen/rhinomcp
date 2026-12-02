"""Grasshopper component lifecycle tools."""

from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import JsonValue, send_grasshopper_command


@mcp.tool(
    title="List Grasshopper components",
    annotations=ToolAnnotations(
        title="List Grasshopper components",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_list_components(
    ctx: Context,
    category: Optional[str] = None,
    name: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    """List components on the active Grasshopper canvas."""
    params: Dict[str, Any] = {"limit": limit}
    if category:
        params["category"] = category
    if name:
        params["name"] = name
    return send_grasshopper_command("gh_list_components", params)


@mcp.tool(
    title="Get Grasshopper component info",
    annotations=ToolAnnotations(
        title="Get Grasshopper component info",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_get_component_info(
    ctx: Context,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
) -> Dict[str, Any]:
    """Get detailed metadata for one Grasshopper canvas object."""
    params: Dict[str, Any] = {}
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    return send_grasshopper_command("gh_get_component_info", params)


@mcp.tool(
    title="Add Grasshopper component",
    annotations=ToolAnnotations(
        title="Add Grasshopper component",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_add_component(
    ctx: Context,
    component_name: Optional[str] = None,
    component_guid: Optional[str] = None,
    position: Optional[List[float]] = None,
    nickname: Optional[str] = None,
    value: Optional[JsonValue] = None,
    min: Optional[float] = None,
    max: Optional[float] = None,
    decimals: Optional[int] = None,
    content: Optional[str] = None,
    text: Optional[str] = None,
    size: Optional[List[float]] = None,
    draw_paths: Optional[bool] = None,
    draw_indices: Optional[bool] = None,
) -> Dict[str, Any]:
    """Add a Grasshopper component to the active canvas.

    Provide component_name or component_guid. If both are supplied, the GUID is
    resolved first to avoid ambiguous names.

    A Panel also takes size ([width, height] in canvas units; the default is
    160 x 100), draw_paths and draw_indices. They are refused on any other
    object. The result reports the size Grasshopper applied.
    """
    params: Dict[str, Any] = {}
    if component_name:
        params["component_name"] = component_name
    if component_guid:
        params["component_guid"] = component_guid
    if position is not None:
        params["position"] = position
    if nickname:
        params["nickname"] = nickname
    if value is not None:
        params["value"] = value
    if min is not None:
        params["min"] = min
    if max is not None:
        params["max"] = max
    if decimals is not None:
        params["decimals"] = decimals
    if content is not None:
        params["content"] = content
    if text is not None:
        params["text"] = text
    if size is not None:
        params["size"] = size
    if draw_paths is not None:
        params["draw_paths"] = draw_paths
    if draw_indices is not None:
        params["draw_indices"] = draw_indices
    return send_grasshopper_command("gh_add_component", params)


@mcp.tool(
    title="Lay out Grasshopper components",
    annotations=ToolAnnotations(
        title="Lay out Grasshopper components",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_layout_components(
    ctx: Context,
    component_ids: Optional[List[str]] = None,
    include_groups: bool = False,
    x_spacing: float = 220,
    y_spacing: float = 90,
    start_position: Optional[List[float]] = None,
    recompute: bool = False,
) -> Dict[str, Any]:
    """Lay out Grasshopper canvas objects using wires as a left-to-right graph.

    x_spacing and y_spacing are the grid pitch. An object too large for its
    cell, such as a Panel taller than y_spacing, pushes the objects after it
    further along, so laid-out objects do not overlap.
    """
    params: Dict[str, Any] = {
        "include_groups": include_groups,
        "x_spacing": x_spacing,
        "y_spacing": y_spacing,
        "recompute": recompute,
    }
    if component_ids:
        params["component_ids"] = component_ids
    if start_position is not None:
        params["start_position"] = start_position
    return send_grasshopper_command("gh_layout_components", params)


@mcp.tool(
    title="Delete Grasshopper component",
    annotations=ToolAnnotations(
        title="Delete Grasshopper component",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def gh_delete_component(
    ctx: Context,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
) -> Dict[str, Any]:
    """Delete one Grasshopper canvas object."""
    params: Dict[str, Any] = {}
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    return send_grasshopper_command("gh_delete_component", params)


@mcp.tool(
    title="Update Grasshopper component",
    annotations=ToolAnnotations(
        title="Update Grasshopper component",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_update_component(
    ctx: Context,
    instance_id: Optional[str] = None,
    nickname: Optional[str] = None,
    new_nickname: Optional[str] = None,
    position: Optional[List[float]] = None,
    enabled: Optional[bool] = None,
    preview: Optional[bool] = None,
    size: Optional[List[float]] = None,
    draw_paths: Optional[bool] = None,
    draw_indices: Optional[bool] = None,
) -> Dict[str, Any]:
    """Update basic Grasshopper object metadata, position, enabled state, or preview state.

    On a Panel, size ([width, height] in canvas units), draw_paths and
    draw_indices change how it is shown; resizing keeps its position. They are
    refused on any other object.
    """
    params: Dict[str, Any] = {}
    if instance_id:
        params["instance_id"] = instance_id
    if nickname:
        params["nickname"] = nickname
    if new_nickname is not None:
        params["new_nickname"] = new_nickname
    if position is not None:
        params["position"] = position
    if enabled is not None:
        params["enabled"] = enabled
    if preview is not None:
        params["preview"] = preview
    if size is not None:
        params["size"] = size
    if draw_paths is not None:
        params["draw_paths"] = draw_paths
    if draw_indices is not None:
        params["draw_indices"] = draw_indices
    return send_grasshopper_command("gh_update_component", params)


@mcp.tool(
    title="Clear Grasshopper canvas",
    annotations=ToolAnnotations(
        title="Clear Grasshopper canvas",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def gh_clear_canvas(
    ctx: Context,
    include_groups: bool = True,
    recompute: bool = False,
) -> Dict[str, Any]:
    """Delete objects from the active Grasshopper canvas."""
    return send_grasshopper_command(
        "gh_clear_canvas",
        {"include_groups": include_groups, "recompute": recompute},
    )
