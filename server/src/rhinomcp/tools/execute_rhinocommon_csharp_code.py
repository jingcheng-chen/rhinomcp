import os

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import get_rhino_connection, mcp, logger
from typing import Any, Dict, Optional


def _enabled() -> bool:
    return os.getenv("RHINO_MCP_ENABLE_CSHARP", "1").lower() not in ("0", "false", "no")


@mcp.tool(
    title="Run RhinoCommon C# code",
    annotations=ToolAnnotations(
        title="Run RhinoCommon C# code",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def execute_rhinocommon_csharp_code(
    ctx: Context,
    code: str,
    validate_only: bool = False,
    rollback_on_error: bool = False,
    parameters: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Execute RhinoCommon C# code directly in Rhino.

    This tool allows you to execute C# code that uses the RhinoCommon API directly.
    The code is compiled and executed at runtime using Roslyn.

    IMPORTANT NOTES:
    ================
    1. The code runs in a scripting context with the following globals available:
       - `doc`: The active RhinoDoc (Rhino.RhinoDoc)
       - `output`: A StringBuilder to capture output (use output.AppendLine("..."))

    2. Common namespaces are pre-imported:
       - System, System.Collections.Generic, System.Linq
       - Rhino, Rhino.Geometry, Rhino.DocObjects, Rhino.Commands

       Grasshopper types are available by their full name, with no import,
       e.g. `Grasshopper.Instances.ActiveCanvas` or
       `Grasshopper.Kernel.Special.GH_Panel` (plugin 0.5.2 and later).

    3. Use `output.AppendLine()` to return results to the caller (like print() in Python)

    Prefer structured modeling tools (create_objects, extrude_profile, loft, cut_holes, boolean_*, Grasshopper tools) when one fits; use this script only for one-off analysis or operations without a typed wrapper.

    Parameters:
    - code: The C# code to execute
    - validate_only: Compile and return diagnostics without running the script (default False)
    - rollback_on_error: When true and the script fails, undo its Rhino undo record automatically and report rolled_back/rollback_status (default False). External file/network/process side effects are not undone.

    Example Usage:
    --------------
    Task: "Create a sphere at the origin"

    ```csharp
    var sphere = new Sphere(Point3d.Origin, 5.0);
    var brep = sphere.ToBrep();
    doc.Objects.AddBrep(brep);
    doc.Views.Redraw();
    output.AppendLine($"Created sphere with radius 5 at origin");
    ```

    Task: "List all curves in the document"

    ```csharp
    var curves = doc.Objects.FindByObjectType(ObjectType.Curve);
    output.AppendLine($"Found {curves.Length} curves:");
    foreach (var obj in curves)
    {
        output.AppendLine($"  - {obj.Id}: {obj.Name ?? "(unnamed)"}");
    }
    ```

    Task: "Create a line between two points"

    ```csharp
    var start = new Point3d(0, 0, 0);
    var end = new Point3d(10, 10, 0);
    var line = new Line(start, end);
    doc.Objects.AddLine(line);
    doc.Views.Redraw();
    output.AppendLine($"Created line from {start} to {end}");
    ```

    Common Mistakes to Avoid:
    - Forgetting to use `output.AppendLine()` to return results
    - Not calling `doc.Views.Redraw()` after adding objects
    - Using types without their namespace (use Point3d, not Rhino.Geometry.Point3d)

    Returns:
    - success: Whether the code executed successfully
    - output: Any output from output.AppendLine() calls
    - message: Error message if failed (includes compilation errors)
    - on failure: phase, line, error_type, diagnostics, rollback_status="manual_undo"

    Document changes the script makes are recorded as one undo step, so a
    single `undo` reverses them, including after a script that fails partway.
    They are not rolled back automatically. Files written, network calls and
    processes started by the script are outside Rhino's undo and stay.

    Safety: this tool compiles+runs arbitrary C# inside Rhino. Gated by the
    RHINO_MCP_ENABLE_CSHARP env var (default on for local dev). Set to "0"
    to refuse calls — recommended when the MCP server is exposed to
    untrusted clients.
    """
    if not _enabled():
        return {
            "success": False,
            "message": "execute_rhinocommon_csharp_code is disabled. "
            "Set RHINO_MCP_ENABLE_CSHARP=1 to enable.",
        }
    try:
        logger.info("Executing RhinoCommon C# code")
        rhino = get_rhino_connection()
        params = {"code": code, "validate_only": validate_only}
        if rollback_on_error:
            params["rollback_on_error"] = True
        if parameters is not None:
            params["parameters"] = parameters
        return rhino.send_command("execute_rhinocommon_csharp_code", params)

    except Exception as e:
        logger.error(f"Error executing C# code: {str(e)}")
        raise
