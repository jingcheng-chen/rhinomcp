from typing import Any, Dict

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp


@mcp.tool(
    title="Save document copy",
    annotations=ToolAnnotations(
        title="Save document copy",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def save_document_copy(
    ctx: Context,
    path: str,
    overwrite: bool = False,
) -> Dict[str, Any]:
    """
    Save a .3dm copy of the active Rhino document to a file and verify it by
    reading the saved archive back. Use it to deliver the model as a file.

    The document in Rhino is left as it is: same path, name, modified flag and
    selection, and no undo record. This is "save a copy", not "save as".

    Parameters:
    - path: absolute path ending in .3dm. It is a path on the machine Rhino
      runs on. That is not the MCP client's machine when RHINO_MCP_HOST points
      to another host. The folder must already exist. A leading ~ is refused.
    - overwrite: replace an existing file at path. Default false: an existing
      file is kept and the call is refused.

    The copy is written beside the destination, read back, and only then moved
    into place. If the write or the read-back fails, an existing file at path
    is left unchanged.

    Returns:
    - path: the resolved absolute path on the Rhino host
    - overwritten: true when an existing file was replaced
    - file_size_bytes
    - archive: facts read back from the saved file: units, file_version (the
      Rhino version, for example 8), object_count and counts_by_type. Hidden
      objects are in the file and are counted, so object_count can be higher
      than the one get_context reports.
    - geometry_validity: valid_count, invalid_count, invalid_object_ids (at
      most 50) and invalid_ids_truncated. Reported apart from archive: a file
      can read back fine and still hold invalid geometry. Open curves and open
      surfaces are valid.

    Example:
        save_document_copy(path="/Users/ada/Models/bracket.3dm")
        -> {"path": "/Users/ada/Models/bracket.3dm", "overwritten": false,
            "file_size_bytes": 170345,
            "archive": {"units": "Millimeters", "file_version": 8,
                        "object_count": 3,
                        "counts_by_type": {"BREP": 1, "SURFACE": 1, "CURVE": 1}},
            "geometry_validity": {"valid_count": 3, "invalid_count": 0,
                                  "invalid_object_ids": [],
                                  "invalid_ids_truncated": false}}

    Requires plugin 0.5.3.
    """
    params: Dict[str, Any] = {"path": path}
    if overwrite:
        params["overwrite"] = True
    return get_rhino_connection().send_command("save_document_copy", params)
