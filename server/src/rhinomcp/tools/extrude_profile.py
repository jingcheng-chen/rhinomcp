from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp
from rhinomcp.tools._params import positive_number, vector3


@mcp.tool(
    title="Extrude profile",
    annotations=ToolAnnotations(
        title="Extrude profile",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def extrude_profile(
    ctx: Context,
    outer_curve_id: str,
    direction: List[float],
    length: float,
    inner_curve_ids: Optional[List[str]] = None,
    name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Extrude a planar profile with holes into one closed solid.

    Use this instead of a script for a hollow or perforated extrusion: a
    chimney shaft with flues, a wall with openings, a plate with bolt holes, a
    tube. The outer curve bounds the profile and each inner curve becomes an
    opening that runs through the whole solid. The source curves are kept.

    How it differs from its neighbours:
    - extrude_curve takes one curve and cannot make holes; it also accepts open
      curves and makes a surface from them. Use extrude_curve for those.
    - create_planar_region makes the flat face with holes and stops there. You
      do not need to call it first: extrude_profile checks the loops itself.

    Parameters:
    - outer_curve_id: closed planar curve bounding the profile
    - direction: [x, y, z] in world coordinates. Only the direction is used,
      so [0, 0, 1] and [0, 0, 10] mean the same. It need not be the plane's
      normal, but it must leave the profile plane.
    - length: extrusion distance along direction, in model units, above zero
    - inner_curve_ids: closed curves that become through-openings. They must be
      coplanar with the outer curve, strictly inside it, and must not touch,
      cross or contain each other.
    - name: name for the created solid

    Refused before anything is added: a zero direction, a direction lying in
    the profile plane, an open, nonplanar or self-intersecting curve, and holes
    that are not coplanar, touch, cross or are nested.

    Returns:
    - id: the created solid
    - is_solid: always true; a result that is not one valid closed solid is
      refused
    - face_count, inner_loop_count
    - extrusion_vector: unit direction × length, as applied
    - volume: in cubic model units. Compare it with profile area × height.
    - message

    Example:
        extrude_profile(outer_curve_id=shaft, inner_curve_ids=[flue_a, flue_b],
                        direction=[0, 0, 1], length=2400, name="chimney shaft")
        -> {"id": "...", "is_solid": true, "face_count": 14,
            "inner_loop_count": 2, "extrusion_vector": [0, 0, 2400],
            "volume": 1296000000.0, "message": "..."}

    Requires plugin 0.5.3.
    """
    params: Dict[str, Any] = {
        "outer_curve_id": outer_curve_id,
        "inner_curve_ids": inner_curve_ids or [],
        "direction": vector3("extrude_profile", "direction", direction, nonzero=True),
        "length": positive_number("extrude_profile", "length", length),
    }
    if name is not None:
        params["name"] = name
    return get_rhino_connection().send_command("extrude_profile", params)
