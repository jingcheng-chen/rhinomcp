"""Read-only connection diagnostics for the RhinoMCP bridge."""

from dataclasses import asdict
from typing import Any, Dict
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp import server
from rhinomcp.server import mcp


@mcp.tool(
    title="Get connection diagnostics",
    annotations=ToolAnnotations(
        title="Get connection diagnostics",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def get_connection_diagnostics(ctx: Context, timeout_seconds: float = 3.0) -> Dict[str, Any]:
    """Diagnose the configured Rhino bridge endpoint without changing anything.

    Classifies bridge_unreachable (nothing listens; run mcpstart in Rhino),
    bridge_not_rhinomcp (another program owns the port), version skew, and
    document availability. Use this once after a connection error instead of
    guessing or looping retries; it does not contact PyPI/Yak and is bounded by
    timeout_seconds.
    """
    from rhinomcp import doctor

    timeout = max(0.5, min(float(timeout_seconds), 10.0))
    found = doctor.probe(server.RHINO_HOST, server.RHINO_PORT, timeout)
    checks = [doctor.check_bridge(found, server.RHINO_HOST, server.RHINO_PORT)]
    if found.code == doctor.BRIDGE_OK:
        checks.append(doctor.check_versions(found))
        checks.append(doctor.check_document(found))
    failed = [c for c in checks if c.status == "fail"]
    return {
        "ok": not failed and found.code == doctor.BRIDGE_OK,
        "code": found.code,
        "host": server.RHINO_HOST,
        "port": server.RHINO_PORT,
        "checks": [asdict(c) for c in checks],
        "suggested_action": failed[0].remediation if failed else None,
    }
