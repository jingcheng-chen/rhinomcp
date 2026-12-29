"""Grasshopper batched graph mutation tools."""

from typing import Any, Dict, List, Optional
from mcp.types import ToolAnnotations

from mcp.server.mcpserver import Context

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command
from rhinomcp.tools.grasshopper_preview_policy import PreviewPolicy, normalize_preview_policy


@mcp.tool(
    title="Mutate Grasshopper graph",
    annotations=ToolAnnotations(
        title="Mutate Grasshopper graph",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_mutate_graph(
    ctx: Context,
    operations: List[Dict[str, Any]],
    graph_id: Optional[str] = None,
    preview_policy: Optional[PreviewPolicy] = None,
    groups: Optional[List[Dict[str, Any]]] = None,
    layout: Optional[Dict[str, Any]] = None,
    verify: Optional[Dict[str, Any]] = None,
    fail_on_verification_error: bool = False,
    recompute: bool = True,
    rollback_on_error: bool = True,
    open_canvas: bool = True,
) -> Dict[str, Any]:
    """Batch edit, rewire, and verify an existing or new Grasshopper graph.

    Use this after gh_build_graph for transactional follow-up edits. Selectors in
    source, target, layout targets, groups, and preview_policy can be
    request-local aliases, persisted aliases, Grasshopper instance GUIDs, or
    nicknames. Port selection supports indices or names/nicknames:
    source_output_name="R", target_input_name="L".

    Supported operations (the ``op`` field is case-insensitive):
    - create: alias + component_name/component_guid (optional nickname,
      position, preview, enabled).
    - connect: source + target (+ optional source_output_name/target_input_name
      and source_output_index/target_input_index).
    - set: target + value (+ input_name/input_index; spelling is "set", NOT
      "update_value"). Use this to write a slider, toggle, panel or scalar
      component input. Prefer gh_set_parameter_value for one-off scalar edits.
    - update: target + properties such as nickname/new_nickname, alias, role,
      position, preview, enabled, or Panel size/draw options. This changes
      object metadata, not a value.
    - disconnect: target + source (or disconnect_all=true).
    - delete: target.
    - recompute: no fields; forces a solution.

    Example operations:
    [
      {"op": "create", "alias": "div", "component_name": "Divide Curve"},
      {"op": "connect", "source": "crv", "target": "div", "target_input_name": "C"},
      {"op": "set", "target": "div", "input_name": "N", "value": 64},
      {"op": "update", "target": "div", "nickname": "SampleCount"}
    ]

    Use gh_set_parameter_value to change a single input when you do not need a
    batch transaction; it is shorter and runs the solution automatically. Use
    this tool's ``set`` operation when several edits must share rollback,
    verification, layout or one graph transaction.

    A create or update operation on a Panel also takes size ([width, height]
    in canvas units), draw_paths and draw_indices; resizing keeps the Panel's
    position. They are refused on any other object.
    """
    params: Dict[str, Any] = {
        "operations": operations,
        "fail_on_verification_error": fail_on_verification_error,
        "recompute": recompute,
        "rollback_on_error": rollback_on_error,
        "open_canvas": open_canvas,
    }
    if graph_id is not None:
        params["graph_id"] = graph_id
    if preview_policy is not None:
        params["preview_policy"] = normalize_preview_policy(preview_policy)
    if groups is not None:
        params["groups"] = groups
    if layout is not None:
        params["layout"] = layout
    if verify is not None:
        params["verify"] = verify
    return send_grasshopper_command("gh_mutate_graph", params)
