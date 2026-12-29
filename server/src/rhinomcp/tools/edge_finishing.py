"""Fillet and chamfer Brep edges with diagnostics."""

from typing import Any, Dict, List, Optional
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp.server import mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


def _send_finish(command: str, ctx: Context, object_id: str, radius: float, edge_indices: Optional[List[int]] = None, delete_sources: bool = True, name: Optional[str] = None) -> Dict[str, Any]:
    params: Dict[str, Any] = {"object_id": object_id, "radius": radius, "delete_sources": delete_sources}
    if edge_indices:
        params["edge_indices"] = edge_indices
    if name:
        params["name"] = name
    return send_grasshopper_command(command, params)


@mcp.tool(title="Fillet Brep edges", annotations=ToolAnnotations(title="Fillet Brep edges", read_only_hint=False, destructive_hint=True, open_world_hint=False))
def fillet_edges(ctx: Context, object_id: str, radius: float, edge_indices: Optional[List[int]] = None, delete_sources: bool = True, name: Optional[str] = None) -> Dict[str, Any]:
    """Fillet all or selected edges of a Brep/Extrusion. Fails without changing the document and returns diagnostics (edge counts, lengths) when Rhino cannot build the blend."""
    return _send_finish("fillet_edges", ctx, object_id, radius, edge_indices, delete_sources, name)


@mcp.tool(title="Chamfer Brep edges", annotations=ToolAnnotations(title="Chamfer Brep edges", read_only_hint=False, destructive_hint=True, open_world_hint=False))
def chamfer_edges(ctx: Context, object_id: str, radius: float, edge_indices: Optional[List[int]] = None, delete_sources: bool = True, name: Optional[str] = None) -> Dict[str, Any]:
    """Chamfer all or selected edges of a Brep/Extrusion with distance radius. Fails atomically with diagnostics."""
    return _send_finish("chamfer_edges", ctx, object_id, radius, edge_indices, delete_sources, name)
