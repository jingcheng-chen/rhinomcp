"""Grasshopper batched graph mutation tools."""

from typing import Any, Dict, List, Optional
from mcp.types import ToolAnnotations

from mcp.server.mcpserver import Context

from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command
from rhinomcp.tools._grasshopper_preview_policy import (
    PreviewPolicy,
    normalize_preview_policy,
)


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

    Use this after gh_build_graph for follow-up edits that belong together: they
    share one rollback, one solve and one verification. For a single value,
    gh_set_parameter_value is shorter. Selectors in source, target, layout
    targets, groups, and preview_policy can be request-local aliases, persisted
    aliases, Grasshopper instance GUIDs, or nicknames.

    Operations, by op:
    - create: alias and component_name or component_guid; optional nickname,
      position, value (with min/max/decimals), preview, enabled, role.
    - connect: source and target; the ports by source_output_name or
      source_output_index and target_input_name or target_input_index.
    - set: target and value; input_name or input_index on a component. A
      geometry input takes {"kind": "rhino_id", "id": "<guid>"} and copies that
      Rhino object's geometry.
    - update: target and any of nickname, position, preview, enabled, alias,
      role. It does not write a value; set does.
    - disconnect: target and source, or disconnect_all.
    - delete: target.
    - recompute: solves even with recompute=False.

    Insert a component between two existing ones:
    operations=[
        {"op": "disconnect", "source": "source-guid", "target": "target-guid", "target_input_name": "L"},
        {"op": "create", "alias": "flatten", "component_name": "Flatten Tree"},
        {"op": "connect", "source": "source-guid", "source_output_name": "G", "target": "flatten"},
        {"op": "connect", "source": "flatten", "target": "target-guid", "target_input_name": "L"},
    ]

    Use layout={"enabled": True, "targets": ["source-guid", "flatten", "target-guid"], "max_columns": 4}
    to keep the edited area readable.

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
