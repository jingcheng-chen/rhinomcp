"""Read-only Grasshopper solution risk assessment."""

from typing import Any, Dict
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Assess Grasshopper solution risk",
    annotations=ToolAnnotations(
        title="Assess Grasshopper solution risk",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_assess_solution(ctx: Context) -> Dict[str, Any]:
    """Read-only preflight: estimate whether solving the active GH graph may be heavy.

    Reports component and preview counts, Mesh Ray workload estimate, risk level,
    warnings and recommendations. Call this before gh_run_solution on large
    graphs; disable preview with gh_set_preview_enabled(false) when advised, and
    save the definition first.
    """
    return send_grasshopper_command("gh_assess_solution", {})
