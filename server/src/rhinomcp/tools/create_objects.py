from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import get_rhino_connection, mcp, logger
from typing import Any, List, Dict


@mcp.tool(
    title="Create objects",
    annotations=ToolAnnotations(
        title="Create objects",
        read_only_hint=False,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def create_objects(ctx: Context, objects: List[Dict[str, Any]]) -> str:
    """
    Create multiple objects at once in the Rhino document.

    Parameters:
    - objects: A list of dictionaries, each containing the parameters for a single object

    Each object should have the following values:
    - type: Object type ("POINT", "LINE", "POLYLINE", "BOX", "SPHERE", etc.)
    - name: Optional name for the object
    - color: Optional [r, g, b] color values (0-255) for the object
    - params: Type-specific parameters dictionary (see documentation for each type in create_object() function)
    - translation: Optional [x, y, z] translation vector
    - rotation: Optional [x, y, z] rotation in radians
    - scale: Optional [x, y, z] scale factors

    Placement: BOX is centered on its translation, not standing on it. Its
    bounds are translation -/+ [width/2, length/2, height/2], so a box that
    should sit on the ground plane needs translation z = height/2. For a box
    whose minimum corner is [x, y, z], pass
    translation=[x+width/2, y+length/2, z+height/2]. See create_object() for
    how the other types are positioned.

    A large batch can take a while. If this tool reports a timeout, the objects
    have probably been created anyway: call get_last_change_result before
    repeating it.

    Returns:
    A message indicating the created objects.

    Examples of params:
    [
        {
            "type": "POINT",
            "name": "Point 1",
            "params": {"x": 0, "y": 0, "z": 0}
        },
        {
            "type": "LINE",
            "name": "Line 1",
            "params": {"start": [0, 0, 0], "end": [1, 1, 1]}
        },
        {
            "type": "POLYLINE",
            "name": "Polyline 1",
            "params": {"points": [[0, 0, 0], [1, 1, 1], [2, 2, 2]]}
        },
        {
            "type": "CURVE",
            "name": "Curve 1",
            "params": {"points": [[0, 0, 0], [1, 1, 1], [2, 2, 2]], "degree": 3}
        },
        {
            "type": "BOX",
            "name": "Box 1",
            "color": [255, 0, 0],
            "params": {"width": 1.0, "length": 1.0, "height": 1.0},
            "translation": [0, 0, 0],
            "rotation": [0, 0, 0],
            "scale": [1, 1, 1]
        },
        {
            "type": "SPHERE",
            "name": "Sphere 1",
            "color": [0, 255, 0],
            "params": {"radius": 1.0},
            "translation": [0, 0, 0],
            "rotation": [0, 0, 0],
            "scale": [1, 1, 1]
        }
    ]
    """
    try:
        # Get the global connection
        rhino = get_rhino_connection()
        # Key every item by its position. Names are not unique (seven parts
        # can all be "Porch post"), and as keys they collapsed to the last
        # item (issue #84). The name still travels inside each payload.
        command_params = {f"object_{i}": obj for i, obj in enumerate(objects)}
        labels = {
            f"object_{i}": (
                f"item {i} '{obj['name']}'" if obj.get("name") else f"item {i}"
            )
            for i, obj in enumerate(objects)
        }

        result = rhino.send_command("create_objects", command_params)

        success_count = result.get("success_count", 0)
        failure_count = result.get("failure_count", 0)
        total = result.get("total", len(objects))

        # Build response message
        if failure_count == 0:
            return f"Successfully created {success_count} object(s)"
        elif success_count == 0:
            errors = result.get("errors", [])
            error_details = "; ".join(
                f"{labels.get(e['name'], e['name'])}: {e['error']}" for e in errors
            )
            return f"Failed to create any objects. Errors: {error_details}"
        else:
            errors = result.get("errors", [])
            error_details = "; ".join(
                f"{labels.get(e['name'], e['name'])}: {e['error']}" for e in errors
            )
            return f"Partial success: Created {success_count}/{total} objects. {failure_count} failed: {error_details}"
    except Exception as e:
        logger.error(f"Error creating objects: {str(e)}")
        raise
