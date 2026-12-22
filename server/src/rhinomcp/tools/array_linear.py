from typing import Any, Dict, List

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp
from rhinomcp.tools._params import object_ids as checked_ids
from rhinomcp.tools._params import vector3, whole_number

MAX_COPIES = 1000


@mcp.tool(
    title="Linear array",
    annotations=ToolAnnotations(
        title="Linear array",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def array_linear(
    ctx: Context,
    object_ids: List[str],
    step: List[float],
    count: int,
) -> Dict[str, Any]:
    """
    Copy objects at equal steps along a vector, in one call and one undo step.

    Use this instead of a script or a loop of create and modify calls for
    repeated elements: rafters, studs, posts, steps, bays of a frame.

    Parameters:
    - object_ids: one or more distinct objects to copy
    - step: [x, y, z] offset between neighbouring instances, in world
      coordinates. Must not be zero.
    - count: total number of instances INCLUDING the originals, at least 2.
      count=7 leaves each original in place and adds 6 copies of it, at
      1 × step up to 6 × step.

    Limit: number of object_ids × (count − 1) may be at most 1000 copies per
    call. Split a larger array into several calls.

    Each copy keeps its source's layer, name, colour, material and user
    strings. Grouped sources: the copies made at one step form new groups of
    their own, as Rhino's Copy and Array commands do, so each station can be
    selected as a unit and the source group is not enlarged.

    Nothing is added unless every copy can be made: an unknown id, a repeated
    id or a count over the limit is refused first.

    Returns:
    - copy_count: number of copies made
    - step, count: as applied
    - copies: one row per copy, ordered by source (in the order given) and
      then by step: {source_id, step_index, offset: [x, y, z], id}.
      offset is step_index × step.
    - message

    Example:
        array_linear(object_ids=[post, beam], step=[600, 0, 0], count=7)
        -> {"copy_count": 12, "step": [600, 0, 0], "count": 7,
            "copies": [{"source_id": post, "step_index": 1,
                        "offset": [600, 0, 0], "id": "..."}, ...]}

    Requires plugin 0.5.3.
    """
    ids = checked_ids("array_linear", "object_ids", object_ids)
    whole_number("array_linear", "count", count, 2, MAX_COPIES + 1)
    copies = len(ids) * (count - 1)
    if copies > MAX_COPIES:
        raise ValueError(
            f"array_linear would make {copies} copies ({len(ids)} object(s) × "
            f"{count - 1} step(s)); the limit is {MAX_COPIES} per call. Lower "
            "count or pass fewer object_ids."
        )
    params: Dict[str, Any] = {
        "object_ids": ids,
        "step": vector3("array_linear", "step", step, nonzero=True),
        "count": count,
    }
    return get_rhino_connection().send_command("array_linear", params)
