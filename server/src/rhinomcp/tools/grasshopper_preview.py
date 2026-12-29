"""Grasshopper live preview capture tools."""

import base64
import json
from mcp.types import TextContent, ToolAnnotations
from typing import Any, Dict, List, Optional

from mcp.server.mcpserver import Context, Image

from rhinomcp.server import logger, mcp
from rhinomcp.tools._grasshopper_common import send_grasshopper_command


@mcp.tool(
    title="Capture Grasshopper preview",
    annotations=ToolAnnotations(
        title="Capture Grasshopper preview",
        read_only_hint=True,
        destructive_hint=False,
        open_world_hint=False,
    ),
)
def gh_capture_preview(
    ctx: Context,
    viewport: str = "perspective",
    width: int = 800,
    height: int = 600,
    show_grid: bool = True,
    show_axes: bool = True,
    show_cplane_axes: bool = False,
    graph_id: Optional[str] = None,
    targets: Optional[List[str]] = None,
    include_hidden: bool = False,
    recompute: bool = True,
    open_canvas: bool = True,
    padding_factor: float = 1.15,
    save_to_path: Optional[str] = None,
    overwrite: bool = False,
    return_image: bool = True,
    isolate_targets: Optional[List[str]] = None,
):
    """Capture live Grasshopper preview in a Rhino viewport without baking.

    The plugin computes preview bounds from visible IGH_PreviewObject
    ClippingBox values, optionally filtered by graph_id or aliases/GUIDs in
    targets, zooms the Rhino viewport to those bounds, and returns a PNG image.
    """
    params: Dict[str, Any] = {
        "viewport": viewport,
        "width": max(100, min(width, 4096)),
        "height": max(100, min(height, 4096)),
        "show_grid": show_grid,
        "show_axes": show_axes,
        "show_cplane_axes": show_cplane_axes,
        "include_hidden": include_hidden,
        "recompute": recompute,
        "open_canvas": open_canvas,
        "padding_factor": padding_factor,
    }
    if graph_id is not None:
        params["graph_id"] = graph_id
    if targets is not None:
        params["targets"] = targets

    if isolate_targets is not None:
        params["isolate_targets"] = isolate_targets
    if save_to_path is not None:
        params["save_to_path"] = save_to_path
    if overwrite:
        params["overwrite"] = True
    if not return_image:
        params["return_image"] = False

    result = send_grasshopper_command("gh_capture_preview", params)
    logger.info(
        "Captured Grasshopper preview '%s' (%sx%s, %s preview objects)",
        result.get("viewport_name", viewport),
        result.get("width", width),
        result.get("height", height),
        result.get("captured_preview_object_count", "?"),
    )
    image_payload = None
    if result.get("return_image", True) and result.get("image_data"):
        image_payload = Image(data=base64.b64decode(result["image_data"]), format="png")
    # Preserve the historical single-Image return for the common no-save call.
    if save_to_path is None and return_image and image_payload is not None:
        return image_payload
    metadata = {
        key: result.get(key)
        for key in (
            "width", "height", "viewport_name", "captured_preview_object_count",
            "saved", "saved_path", "overwritten", "file_size_bytes", "image_sha256",
            "viewport_restored", "return_image",
            "isolated_preview_ids", "isolated_preview_count", "hidden_by_capture_count", "restored",
        )
        if key in result
    }
    response = []
    if image_payload is not None:
        response.append(image_payload)
    response.append(TextContent(type="text", text=json.dumps(metadata, indent=2)))
    return response
