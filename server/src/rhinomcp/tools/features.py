"""Local parameterized script feature registry (save/list/get/run/delete)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from jsonschema import Draft202012Validator
from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations

from rhinomcp.server import get_rhino_connection, mcp

FEATURE_NAME_RE = re.compile(r"^[A-Za-z0-9_-]+$")


def _features_root() -> Path:
    return Path.home() / ".rhinomcp" / "features"


def _feature_dir(name: str) -> Path:
    if not FEATURE_NAME_RE.match(name or ""):
        raise ValueError("Feature name must match [A-Za-z0-9_-]+.")
    root = _features_root().resolve()
    target = (root / name).resolve()
    if root not in target.parents:
        raise ValueError("Invalid feature name.")
    return target


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _load_manifest(name: str) -> dict:
    folder = _feature_dir(name)
    manifest_path = folder / "feature.json"
    if not manifest_path.exists():
        raise FileNotFoundError(f"Feature '{name}' not found.")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


def _validate_schema(schema: dict) -> None:
    if not isinstance(schema, dict):
        raise ValueError("parameters_schema must be a JSON Schema object.")
    Draft202012Validator.check_schema(schema)


@mcp.tool(
    title="Save parameterized feature template",
    annotations=ToolAnnotations(title="Save parameterized feature template", read_only_hint=False, destructive_hint=False, open_world_hint=False),
)
def save_feature(
    ctx: Context,
    name: str,
    parameters_schema: Dict[str, Any],
    script: str,
    description: str = "",
    overwrite: bool = False,
) -> Dict[str, Any]:
    """Save a reusable C# script feature with a JSON Schema for its parameters.

    Stored under ~/.rhinomcp/features/<name>/ as feature.json and script.csx.
    Scripts read values from the injected `parameters` JObject, never via string
    interpolation. Names are restricted to [A-Za-z0-9_-]+.
    """
    folder = _feature_dir(name)
    if (folder / "feature.json").exists() and not overwrite:
        raise ValueError(f"Feature '{name}' already exists; pass overwrite=true to replace it.")
    if not script or not script.strip():
        raise ValueError("script must not be empty.")
    _validate_schema(parameters_schema)
    now = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(script.encode("utf-8")).hexdigest()
    manifest = {
        "name": name,
        "description": description or "",
        "version": 1,
        "parameters_schema": parameters_schema,
        "script_file": "script.csx",
        "script_sha256": digest,
        "created_at": now,
        "updated_at": now,
    }
    _atomic_write(folder / "script.csx", script)
    _atomic_write(folder / "feature.json", json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return {"success": True, "name": name, "directory": str(folder), "script_sha256": digest, "manifest": manifest}


@mcp.tool(
    title="List feature templates",
    annotations=ToolAnnotations(title="List feature templates", read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def list_features(ctx: Context) -> Dict[str, Any]:
    """List saved parameterized script features and their manifest summaries."""
    root = _features_root()
    features = []
    if root.exists():
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            manifest_path = folder / "feature.json"
            if not manifest_path.exists():
                continue
            try:
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            except Exception:
                continue
            features.append({
                "name": manifest.get("name", folder.name),
                "description": manifest.get("description", ""),
                "version": manifest.get("version", 1),
                "parameters_schema": manifest.get("parameters_schema", {}),
                "script_sha256": manifest.get("script_sha256"),
                "updated_at": manifest.get("updated_at"),
            })
    return {"root": str(root), "feature_count": len(features), "features": features}


@mcp.tool(
    title="Get feature template",
    annotations=ToolAnnotations(title="Get feature template", read_only_hint=True, destructive_hint=False, open_world_hint=False),
)
def get_feature(ctx: Context, name: str) -> Dict[str, Any]:
    """Return one feature manifest and its script text."""
    folder = _feature_dir(name)
    manifest = _load_manifest(name)
    script = (folder / manifest.get("script_file", "script.csx")).read_text(encoding="utf-8")
    return {"name": name, "directory": str(folder), "manifest": manifest, "script": script}


@mcp.tool(
    title="Delete feature template",
    annotations=ToolAnnotations(title="Delete feature template", read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
def delete_feature(ctx: Context, name: str) -> Dict[str, Any]:
    """Delete a saved feature directory after name/path validation."""
    folder = _feature_dir(name)
    if not folder.exists():
        raise FileNotFoundError(f"Feature '{name}' not found.")
    shutil.rmtree(folder)
    return {"success": True, "deleted": name}


@mcp.tool(
    title="Run parameterized feature template",
    annotations=ToolAnnotations(title="Run parameterized feature template", read_only_hint=False, destructive_hint=True, open_world_hint=False),
)
def run_feature(
    ctx: Context,
    name: str,
    parameters: Optional[Dict[str, Any]] = None,
    rollback_on_error: bool = True,
    validate_only: bool = False,
) -> Dict[str, Any]:
    """Validate parameter values against the feature schema and execute its C# script in Rhino.

    Parameters are passed as a JSON object in the script global `parameters`
    (read `parameters["x"]`). Invalid parameters are rejected before any command
    is sent. The feature script has the same privileges as the C# script tool
    and is gated by RHINO_MCP_ENABLE_CSHARP.
    """
    from rhinomcp.tools.execute_rhinocommon_csharp_code import _enabled

    if not _enabled():
        return {
            "success": False,
            "message": "execute_rhinocommon_csharp_code is disabled; feature scripts cannot run.",
        }
    folder = _feature_dir(name)
    manifest = _load_manifest(name)
    schema = manifest.get("parameters_schema", {})
    _validate_schema(schema)
    values = parameters or {}
    errors = sorted(Draft202012Validator(schema).iter_errors(values), key=lambda e: list(e.path))
    if errors:
        messages = [f"{'/'.join(map(str, e.path)) or '<root>'}: {e.message}" for e in errors]
        raise ValueError("Feature parameters are invalid: " + "; ".join(messages))
    script = (folder / manifest.get("script_file", "script.csx")).read_text(encoding="utf-8")
    payload: Dict[str, Any] = {
        "code": script,
        "validate_only": validate_only,
        "parameters": values,
    }
    if rollback_on_error:
        payload["rollback_on_error"] = True
    result = get_rhino_connection().send_command("execute_rhinocommon_csharp_code", payload)
    if isinstance(result, dict):
        result = dict(result)
        result["feature"] = {
            "name": name,
            "version": manifest.get("version", 1),
            "script_sha256": manifest.get("script_sha256"),
        }
    return result
