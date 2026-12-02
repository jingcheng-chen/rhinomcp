from typing import Any, Dict

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp


@mcp.tool(
    title="Get last change result",
    annotations=ToolAnnotations(
        title="Get last change result",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def get_last_change_result(ctx: Context) -> Dict[str, Any]:
    """
    Get the result of the most recent change you made, whether or not you
    received it. Call this after a change reported a timeout, instead of
    repeating the change: Rhino finishes a command even when the answer never
    arrives, and repeating it would apply the change twice.

    A change is any tool that alters the document or the Grasshopper canvas,
    including the script tools, undo and redo. Tools that only read never
    replace the kept result, so you can inspect the document first and still
    ask afterwards. Only your own last change is kept, not a history.

    If the change is still running, this call waits for it and then answers.

    Returns found=true with:
    - command: which change this is; check it is the one you are asking about
    - status: "success" or "error"
    - seconds_ago: how long ago it finished
    - document_name: the document it applied to (null when untitled)
    - result: for a success, the change's result exactly as it would have been
      returned, _delta and _health included when perception is on
    - error: for a failed change, its message, code and guidance

    Returns found=false when nothing is kept, for example before your first
    change or after the plugin was restarted. Requires plugin 0.5.2.
    """
    return get_rhino_connection().send_command("get_last_change_result")
