"""Grasshopper batch graph construction tools."""

from typing import Annotated, Any, Dict, List, Optional
from mcp.types import ToolAnnotations

from mcp.server.mcpserver import Context
from pydantic import ConfigDict, Field

# Pydantic refuses typing.TypedDict before Python 3.12.
from typing_extensions import TypedDict

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import JsonValue, send_grasshopper_command
from rhinomcp.tools._grasshopper_preview_policy import (
    PreviewPolicy,
    normalize_preview_policy,
)


class _ValueUpdateRequired(TypedDict):
    target: Annotated[
        str,
        Field(
            min_length=1,
            description=(
                "Object to write to: alias from components (preferred), "
                "persisted alias, Grasshopper instance GUID, or nickname. "
                "This selects the object, not its input port."
            ),
        ),
    ]
    value: Annotated[
        JsonValue,
        Field(
            description=(
                "Value to apply. A control target sets itself (slider numbers "
                "with optional min/max/decimals, toggle booleans, panel strings, "
                "value-list item name or index, floating-parameter data or list). "
                "A Curve, Brep, Surface, Mesh or Geometry parameter or input takes "
                'a Rhino object: {"kind": "rhino_id", "id": "<guid>"} or a list of '
                "them. "
                "A component target writes into the input chosen by "
                "input_name/input_index and replaces its existing sources."
            )
        ),
    ]


class ValueUpdate(_ValueUpdateRequired, total=False):
    """One post-create value target for gh_build_graph's values array."""

    __pydantic_config__ = ConfigDict(extra="forbid")
    input_name: Annotated[
        str,
        Field(
            min_length=1,
            description=(
                "Input port name or nickname on a component target, for example "
                "'B' or 'Radius'. When given it takes precedence over input_index "
                "and input_index is not sent."
            ),
        ),
    ]
    input_index: Annotated[
        int,
        Field(
            ge=0,
            description=(
                "Input port index on a component target, used when input_name "
                "is not given (default 0); omitted when input_name is sent."
            ),
        ),
    ]
    min: Annotated[
        float,
        Field(
            description="Number Slider minimum; lets value sit outside the default 0-1 range."
        ),
    ]
    max: Annotated[
        float,
        Field(
            description="Number Slider maximum; lets value sit outside the default 0-1 range."
        ),
    ]
    decimals: Annotated[
        int,
        Field(ge=0, le=12, description="Number Slider decimal places (0-12)."),
    ]


def _normalize_values(
    values: Optional[List[ValueUpdate]],
) -> Optional[List[Dict[str, Any]]]:
    """Drop input_index when a named input is given; the plugin prefers the index."""
    if values is None:
        return None
    normalized = []
    for entry in values:
        item = dict(entry)
        if item.get("input_name"):
            item.pop("input_index", None)
        normalized.append(item)
    return normalized


@mcp.tool(
    title="Build Grasshopper graph",
    annotations=ToolAnnotations(
        title="Build Grasshopper graph",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_build_graph(
    ctx: Context,
    components: List[Dict[str, Any]],
    connections: Optional[List[Dict[str, Any]]] = None,
    values: Optional[List[ValueUpdate]] = None,
    preview_updates: Optional[Dict[str, Any]] = None,
    preview_policy: Optional[PreviewPolicy] = None,
    groups: Optional[List[Dict[str, Any]]] = None,
    layout: Optional[Dict[str, Any]] = None,
    graph_id: Optional[str] = None,
    recompute: bool = True,
    rollback_on_error: bool = True,
    open_canvas: bool = True,
) -> Dict[str, Any]:
    """Create and wire a Grasshopper graph in one batched canvas operation.

    Each component needs an alias plus component_name or component_guid. Use
    aliases in connections, values, groups, and preview_policy; the response
    returns aliases mapped to generated instance IDs.

    Use gh_mutate_graph for follow-up edits and rewires involving existing
    components by persisted alias, Grasshopper instance GUID, or nickname.

    Number Slider components support value/min/max/decimals. A floating
    parameter such as Integer, Number or Text takes its data in value; a
    Curve, Brep, Surface or Mesh one takes {"kind": "rhino_id", "id": "<guid>"}
    and copies that Rhino object's geometry.
    Components with inputs refuse a component-level value: set their inputs
    with values entries or wires.

    Each values entry is {"target": ..., "value": ...} plus an optional
    input_name or input_index when writing a component input, and min/max/
    decimals for Number Slider targets. target names the object (an alias from
    components is preferred; persisted alias, instance GUID and nickname also
    resolve), not its input port. Use input_name for the port (for example "B"
    or "Radius"); when input_name is given it takes precedence over
    input_index and the index is not sent. Without a name, input_index is used
    (default 0). A component input write sets its data directly and replaces
    existing input sources; a control target changes the control itself.

    A Panel entry also takes size ([width, height] in canvas units; the default
    is 160 x 100), draw_paths and draw_indices. They are refused on any other
    object.

    A group is {"name": ..., "targets": [aliases], "color": [r, g, b] or
    [r, g, b, a]}. Without targets it takes every component in the request.
    Unknown group keys are refused.

    Layout supports max_columns to wrap long dataflow chains into a compact
    readable canvas. Its spacing is a grid pitch: an object too large for its
    cell pushes the ones after it along, so laid-out objects do not overlap.

    Minimal shape:
    components=[
        {"alias": "a", "component_name": "Number Slider", "value": 3.5, "min": 0, "max": 10},
        {"alias": "add", "component_name": "Addition"},
    ],
    connections=[{"source": "a", "target": "add", "target_input_index": 0}],
    values=[{"target": "add", "value": 2.0, "input_name": "B"}],
    layout={"enabled": True, "max_columns": 6}
    """
    params: Dict[str, Any] = {
        "components": components,
        "recompute": recompute,
        "rollback_on_error": rollback_on_error,
        "open_canvas": open_canvas,
    }
    if graph_id is not None:
        params["graph_id"] = graph_id
    if connections is not None:
        params["connections"] = connections
    normalized_values = _normalize_values(values)
    if normalized_values is not None:
        params["values"] = normalized_values
    if preview_updates is not None:
        params["preview_updates"] = preview_updates
    if preview_policy is not None:
        params["preview_policy"] = normalize_preview_policy(preview_policy)
    if groups is not None:
        params["groups"] = groups
    if layout is not None:
        params["layout"] = layout
    return send_grasshopper_command("gh_build_graph", params)
