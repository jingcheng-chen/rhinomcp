from typing import Any, Dict, List

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp
from rhinomcp.tools._params import object_ids as checked_ids
from rhinomcp.tools._params import positive_number, vector3, whole_number

MAX_PLANES = 200


@mcp.tool(
    title="Contour curves",
    annotations=ToolAnnotations(
        title="Contour curves",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def contour_curves(
    ctx: Context,
    object_ids: List[str],
    origin: List[float],
    normal: List[float],
    spacing: float,
    count: int,
) -> Dict[str, Any]:
    """
    Cut objects with a stack of parallel planes and add the cuts as curves.

    Use this instead of a script when you need the section curves themselves
    as geometry: floor outlines at given elevations, courses of a wall or
    chimney, ribs of a hull, profiles to loft or extrude next.

    How it differs from section_profile: section_profile only measures a
    section (area, perimeter, centroid) and adds nothing to the document.
    contour_curves adds the curves and returns their ids. It changes the
    document, in one undo step.

    Parameters:
    - object_ids: one or more distinct surfaces, polysurfaces or extrusions.
      Curves, points and meshes are refused.
    - origin: [x, y, z], a point on plane 0, in world coordinates
    - normal: [x, y, z], the direction the planes are stacked along. Only the
      direction is used; it must not be zero.
    - spacing: distance between neighbouring planes, in model units, above zero
    - count: number of planes, 1 to 200

    Plane k (k = 0 .. count − 1) passes through
    origin + k × spacing × unit normal.

    A plane that misses an object is not an error: it is listed with an empty
    curve_ids. A cut through an open surface gives an open curve, which is
    kept. A cut through a closed solid gives closed curves. Each new curve is
    put on the layer of the object it was cut from.

    Nothing is added unless every cut succeeds: an unknown id or an object of
    the wrong type is refused first.

    Returns:
    - normal: the unit normal used
    - spacing, count: as applied
    - curve_count: curves added in total
    - contours: one entry per source, in the order given:
      {source_id, planes: [{index, offset, curve_ids, closed_count,
      open_count}]}. Every plane is listed for every source. offset is
      index × spacing.
    - message

    Example:
        contour_curves(object_ids=[shaft], origin=[0, 0, 300],
                       normal=[0, 0, 1], spacing=600, count=4)
        -> {"normal": [0, 0, 1], "spacing": 600, "count": 4, "curve_count": 12,
            "contours": [{"source_id": shaft, "planes": [
                {"index": 0, "offset": 0, "curve_ids": ["...", "...", "..."],
                 "closed_count": 3, "open_count": 0}, ...]}]}

    Requires plugin 0.5.3.
    """
    params: Dict[str, Any] = {
        "object_ids": checked_ids("contour_curves", "object_ids", object_ids),
        "origin": vector3("contour_curves", "origin", origin),
        "normal": vector3("contour_curves", "normal", normal, nonzero=True),
        "spacing": positive_number("contour_curves", "spacing", spacing),
        "count": whole_number("contour_curves", "count", count, 1, MAX_PLANES),
    }
    return get_rhino_connection().send_command("contour_curves", params)
