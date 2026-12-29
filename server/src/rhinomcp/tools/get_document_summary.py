from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
import json
from rhinomcp import get_rhino_connection, mcp, logger


@mcp.tool(
    title="Get document summary",
    annotations=ToolAnnotations(
        title="Get document summary",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def get_document_summary(ctx: Context, include_hidden: bool = False) -> str:
    """
    Get a lightweight summary of the current Rhino document.

    This returns aggregated statistics about the model without individual object details:
    - Document metadata (name, units, tolerance, dates)
    - Total object count
    - Object counts grouped by type (e.g., 50 curves, 30 surfaces)
    - Object counts grouped by layer
    - Model-wide bounding box encompassing all objects
    - Full layer hierarchy with parent-child relationships and per-layer object counts

    Use this tool first to understand the model composition before querying specific objects.
    For detailed object information, use get_objects with filters.
    """
    try:
        rhino = get_rhino_connection()
        result = rhino.send_command("get_document_summary", {"include_hidden": True}) if include_hidden else rhino.send_command("get_document_summary")
        return json.dumps(result, indent=2)
    except Exception as e:
        logger.error(f"Error getting document summary from Rhino: {str(e)}")
        raise
