"""Trim-aware geometric measurement tools."""

from typing import Any, Dict, List, Optional
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp


@mcp.tool(
    title="Measure geometry (trim-aware)",
    annotations=ToolAnnotations(
        title="Measure geometry (trim-aware)",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def measure_geometry(
    ctx: Context,
    mode: str,
    object_a_id: Optional[str] = None,
    object_b_id: Optional[str] = None,
    point_a: Optional[List[float]] = None,
    object_id: Optional[str] = None,
    origin: Optional[List[float]] = None,
    direction: Optional[List[float]] = None,
    samples: Optional[int] = None,
) -> Dict[str, Any]:
    """Measure distance, ray hit, thickness or interference with explicit error bounds.

    Modes:
    - distance: object_a_id + object_b_id, or point_a + object_b_id. Brep/Mesh
      geometry is tessellated first so trimmed faces and holes are respected;
      returns distance, method, bound and confidence.
    - ray: object_id + origin + direction. A Brep is tessellated before ray
      casting so holes and trimmed regions are respected (unlike raw Brep
      RayShoot); returns hit, distance, hit_point and mesh_tolerance.
    - thickness: object_id (+ samples, default 200). Area-sampled inward face
      normals give min/p10/median/max thickness; bound is sampled_minimum.
    - interference: object_a_id + object_b_id (two closed Breps). Uses boolean
      intersection and reports interference_volume; failures return warnings,
      never a fabricated zero.

    Every result includes units, tolerance, method, bound, confidence, samples,
    warnings and assumptions. Treat sampled/upper-bound results as estimates.
    """
    params: Dict[str, Any] = {"mode": mode}
    for key, value in {
        "object_a_id": object_a_id,
        "object_b_id": object_b_id,
        "point_a": point_a,
        "object_id": object_id,
        "origin": origin,
        "direction": direction,
        "samples": samples,
    }.items():
        if value is not None:
            params[key] = value
    rhino = get_rhino_connection()
    return rhino.send_command("measure_geometry", params)
