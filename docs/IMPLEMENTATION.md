# RhinoMCP - Implementation Details

This document is a source-oriented reference for the RhinoMCP codebase. It is
intended for agents and contributors who need to understand how the Python MCP
server, JSON contracts, and Rhino/Grasshopper plugin fit together without
reading every source file first.

## Project Overview

RhinoMCP connects AI clients to Rhino 3D and Grasshopper through the Model
Context Protocol (MCP).

- **Author:** Jingcheng Chen
- **License:** MIT
- **Repository:** https://github.com/jingcheng-chen/rhinomcp

The runtime bridge is:

```text
AI client -> Python MCP server -> TCP JSON on 127.0.0.1:1999 -> Rhino C# plugin -> Rhino + Grasshopper
```

The Python server exposes MCP tools. Each tool sends a JSON command to the Rhino
plugin. The plugin executes the command on Rhino's UI thread, then returns a JSON
result to the Python server.

## Architecture

```text
+-------------------------------------------------------------+
| AI Clients                                                  |
| Claude, Cursor, Claude Desktop, custom MCP clients          |
+--------------------+----------------------------------------+
                     |
                     | MCP, normally stdio for local clients
                     v
+--------------------+----------------------------------------+
| Python MCP Server (server/)                                |
| - MCP SDK tool and resource registration                    |
| - Thin tool wrappers                                        |
| - Optional JSON Schema pre-flight validation                |
| - Persistent TCP connection to Rhino                        |
+--------------------+----------------------------------------+
                     |
                     | TCP JSON protocol
                     | 127.0.0.1:1999
                     v
+--------------------+----------------------------------------+
| Rhino Plugin (plugin/)                                     |
| - Rhino command lifecycle: mcpstart, mcpstop, mcptest       |
| - TCP listener inside Rhino                                |
| - Reflection dispatch via [McpCommand] handlers             |
| - Rhino and Grasshopper execution on the UI thread          |
+--------------------+----------------------------------------+
                     |
                     v
              Rhino document and Grasshopper document
```

### Data Flow

```text
MCP tool call
  -> @mcp.tool Python wrapper
  -> RhinoConnection.send_command(command_type, params)
  -> {"type": command_type, "params": {...}}
  -> RhinoMCPServer.ExecuteCommandInternal(...)
  -> RhinoMCPFunctions handler tagged with [McpCommand]
  -> {"status": "success", "result": {...}} or {"status": "error", "message": "..."}
```

## Directory Structure

```text
rhinomcp/
+-- server/                         # Python package published as rhinomcp
|   +-- main.py                      # Local entry point
|   +-- pyproject.toml               # Python package metadata
|   +-- dev.sh                       # Development runner
|   +-- tests/                       # Pytest tests and mock Rhino server
|   +-- src/rhinomcp/
|       +-- __init__.py              # Auto-discovers tool modules
|       +-- server.py                # MCPServer app and TCP connection manager
|       +-- validation.py            # Contract validation helper
|       +-- prompts/                 # MCP prompts
|       +-- static/                  # RhinoScript reference data
|       +-- tools/                   # MCP tool wrappers
|           +-- create_object.py
|           +-- create_objects.py
|           +-- modify_object.py
|           +-- modify_objects.py
|           +-- delete_object.py
|           +-- get_document_summary.py
|           +-- get_objects.py
|           +-- get_object_info.py
|           +-- object_attributes.py
|           +-- analyze_objects.py
|           +-- capture_viewport.py
|           +-- boolean_operations.py
|           +-- curve_operations.py
|           +-- advanced_geometry.py
|           +-- execute_rhinoscript_python_code.py
|           +-- execute_rhinocommon_csharp_code.py
|           +-- run_command.py
|           +-- undo.py
|           +-- undo_group.py
|           +-- grasshopper_document.py
|           +-- grasshopper_catalog.py
|           +-- grasshopper_components.py
|           +-- grasshopper_connections.py
|           +-- grasshopper_parameters.py
|           +-- grasshopper_solution.py
|           +-- grasshopper_build.py
|           +-- grasshopper_mutation.py
|           +-- grasshopper_graph.py
|
+-- plugin/                         # RhinoCommon plugin
|   +-- rhinomcp.csproj              # .NET 8 plugin project
|   +-- rhinomcp.sln                 # Plugin solution
|   +-- manifest.yml                 # Yak package manifest
|   +-- Commands/
|   |   +-- MCPStartCommand.cs
|   |   +-- MCPStopCommand.cs
|   |   +-- MCPTestCommand.cs
|   |   +-- MCPVersionCommand.cs
|   +-- Functions/
|   |   +-- _Registry.cs             # Reflection dispatch table
|   |   +-- _utils.cs                # Shared Rhino helpers
|   |   +-- CreateObject.cs
|   |   +-- CreateObjects.cs
|   |   +-- ModifyObject.cs
|   |   +-- ModifyObjects.cs
|   |   +-- GetDocumentSummary.cs
|   |   +-- GetObjects.cs
|   |   +-- ObjectAttributes.cs
|   |   +-- BooleanOperations.cs
|   |   +-- CurveOperations.cs
|   |   +-- AdvancedGeometry.cs
|   |   +-- ExecuteRhinoscript.cs
|   |   +-- ExecuteRhinoCommonCSharp.cs
|   |   +-- GrasshopperDocument.cs
|   |   +-- GrasshopperCatalog.cs
|   |   +-- GrasshopperComponents.cs
|   |   +-- GrasshopperConnections.cs
|   |   +-- GrasshopperParameters.cs
|   |   +-- GrasshopperSolution.cs
|   |   +-- GrasshopperBuild.cs
|   |   +-- GrasshopperMutation.cs
|   |   +-- GrasshopperGraph.cs
|   |   +-- GrasshopperHelpers.cs
|   |   +-- GrasshopperGraphHelpers.cs
|   |   +-- TestAllFunctions.cs
|   |   +-- TestGrasshopperFunctions.cs
|   +-- Serializers/
|   |   +-- Serializer.cs
|   +-- McpCommandAttribute.cs
|   +-- RhinoMCPPlugin.cs
|   +-- RhinoMCPServer.cs
|   +-- RhinoMCPServerController.cs
|
+-- contracts/                      # JSON protocol contracts
|   +-- protocol.json                # Command envelope and command enum
|   +-- commands/                    # Per-command parameter schemas
|   +-- responses/                   # Shared response schemas
|   +-- common/definitions.json      # Shared schema definitions
|   +-- test_schemas.py              # Schema coverage and validation tests
|
+-- docs/
|   +-- assets/                      # README images, logo, screenshots
|   +-- demo_chats/                  # Example AI conversations
+-- README.md
+-- IMPLEMENTATION.md
```

## Contracts and Protocol

The protocol is contracts-first. `contracts/protocol.json` defines the command
envelope and the complete command enum. Every command should also have a schema
under `contracts/commands/<command>.json`.

### Command Envelope

```json
{
  "type": "command_name",
  "params": {
    "command_specific": "payload"
  }
}
```

### Response Envelope

```json
{
  "status": "success",
  "result": {}
}
```

or:

```json
{
  "status": "error",
  "message": "error description"
}
```

The plugin always returns the envelope. The Python `RhinoConnection` unwraps
successful responses and raises an exception for `status: error`.

### Change Delta (Perception)

When `RHINO_MCP_PERCEPTION` is enabled, the Python server adds an envelope-level
`include_delta` flag to every command, and the plugin attaches a `_delta` block
to the `result` of each mutating (non-ReadOnly) command:

```json
{
  "status": "success",
  "result": {
    "...": "normal command result",
    "_delta": {
      "created_count": 1,
      "deleted_count": 0,
      "count_before": 3,
      "count_after": 4,
      "created_ids": ["..."],
      "deleted_ids": ["..."],
      "truncated": false
    }
  }
}
```

The delta is computed once at the dispatch choke point (`ExecuteCommandInternal`)
by diffing the document's object id set before and after the handler, so it
covers every mutating command, including multi-effect ones like `run_command`
and booleans with `delete_sources`. The counts are exact set differences; there
is no modified count because an in-place transform reuses the same id. To keep a
single operation over a large model from flooding the client's context, the
`created_ids` / `deleted_ids` arrays are included only when their count is within
`DeltaIdListCap` (50); past that they are omitted and `truncated` is set, while
the counts stay exact. This follows the summarize-don't-enumerate approach
`get_document_summary` takes. The flag rides on the envelope rather than in
`params` so it never collides with a command's parameters or trips params
validation. It is off by default, so responses are byte-identical unless
enabled. See `contracts/responses/change_delta.json`.

### Geometry Health (Perception)

With `RHINO_MCP_PERCEPTION` enabled, the same envelope also carries an
`include_health` flag, and the plugin attaches a `_health` block alongside
`_delta` on each mutating command's `result`:

```json
{
  "status": "success",
  "result": {
    "...": "normal command result",
    "_health": {
      "checked_count": 2,
      "invalid_count": 1,
      "issues": [
        { "id": "...", "reason": "Line points are coincident." }
      ],
      "truncated": false
    }
  }
}
```

Health is computed at the same dispatch choke point, over the objects the command
just created (the `after - before` set the delta already derives). Each created
object is checked with `GeometryBase.IsValidWithLog`, which returns the verdict
and a human-readable reason in one pass; only the invalid ones are listed, so a
clean write returns an empty `issues` array rather than a wall of "ok".
`checked_count` and `invalid_count` are always exact; the `issues` list is capped
at `HealthIssueCap` (50) with `truncated` set when some were dropped, the same
summarize-don't-enumerate shape as the delta. Scope matches the delta: created
geometry only, since an in-place modify reuses its id and can't be told apart by
a set diff. The big win is the arbitrary-code and boolean/loft paths, where an
invalid result can otherwise land silently. See
`contracts/responses/change_health.json`.
### Capabilities (Self-Description)

`describe_capabilities` returns what this server itself can do: every command it
handles with a `read_only` and a `supports_dry_run` flag, the perception envelope
flags it honors, and the plugin version. The command list is built from the live
dispatch table (`GetDispatchTable`), so it can't drift from what the server
actually accepts; adding a `[McpCommand]` makes it appear automatically, and both
flags are read off the same attribute the dispatcher gates on.

The Python server uses that answer as a version gate. Server and plugin ship
separately, so a server that knows `dry_run` can end up talking to a plugin that
doesn't: the old plugin drops the flag it has never heard of, runs the real
boolean and deletes the source objects, while the caller reads the reply as a
preview. A command carrying `dry_run` is therefore only sent once the plugin has
advertised `supports_dry_run` for that exact command. The answer is read once per
connection and cached until the socket drops, and every uncertain case (no
`describe_capabilities` at all, a failed read, a command the list doesn't
mention, a missing field) counts as unsupported. Commands without `dry_run` never
trigger the lookup and are sent exactly as before.

This is deliberately distinct from `get_commands`, which lists Rhino's own
application commands (`Box`, `Circle`, ...) for use with `run_command`.
`describe_capabilities` describes the MCP command surface, so an agent can
discover what it can send here rather than guessing. Parameters are not included:
the handlers take an untyped payload, so there is no parameter schema to reflect
at runtime; the authoritative shapes live in `contracts/` and are already
surfaced to clients through the MCP tool list. See
`contracts/responses/capabilities.json`.

### Section Profile (Cross-Section Measurement)

`section_profile` cuts a plane (or a stack of parallel planes) through the
selected objects and reports each cross-section's area, perimeter, centroid, and
whether it closed. It is read-only and adds nothing to the document: the contour
curves are produced in memory with `Brep.CreateContourCurves` /
`Mesh.CreateContourCurves`, joined with `Curve.JoinCurves`, measured, and
discarded. This answers questions no other command can, such as the filled
floor-plate area at a height or a beam's cross-sectional area, without the agent
having to model and delete scratch geometry.

Two modes, exactly one per call:

- `plane`: a single cut, given either as `{axis, value}` for an axis-aligned
  world plane or `{origin, normal}` for an arbitrary plane. The response carries
  the resolved plane, a per-object `profiles` list, and document totals. A single
  cut can produce several loops (a tube, a torus, the two legs of an L); nested
  loops are counted as holes by even-odd depth, so a hollow section reports outer
  area minus its holes, and each loop carries an `is_hole` flag.
- `profile`: a stack of `count` parallel cuts along an axis, spanning the
  selection's extent unless an explicit `start`/`end` is given. The response is
  the sectional-area curve: one `{position, total_section_area, loop_count}` per
  slice, which is what naval and structural section analysis needs.

An area is reported only for a loop that closed and is planar; an open or
fragmented section is marked `closed: false` with a perimeter and no fabricated
area, so the numbers never overstate what was found. See
`contracts/responses/section_profile_result.json`.

### Typed Extrusion, Array and Contours

Three commands cover a workflow agents otherwise script: a hollow extrusion,
repeated elements and section curves. Each parses and validates every input and
computes all new geometry in memory before the first `doc.Objects.Add*`. The
dispatcher gives a mutating command one undo record but does not roll back on
an exception, so a handler whose add fails midway deletes what it added
(`DeleteAdded` in `Functions/_shared.cs`) and then throws.

- `extrude_profile` (`Functions/ExtrudeProfile.cs`) extrudes an outer curve and
  optional inner curves into one closed Brep. The loop checks are shared with
  `create_planar_region` through `BuildPlanarProfile`
  (`Functions/PlanarProfile.cs`), which returns the validated curves, the plane
  and the single planar face. The solid is built with
  `BrepFace.CreateExtrusion(path, cap: true)`. Two RhinoCommon behaviours are
  handled explicitly: a path lying in the profile plane does not fail but
  returns a flat Brep that still reports `IsValid` and `IsSolid`, so the
  direction is checked against the plane normal at the document angle
  tolerance before building; and the result faces inward when the path runs
  along the face normal, so it is flipped to face outward. `volume` is always
  positive.
- `array_linear` (`Functions/ArrayLinear.cs`) copies objects at `k × step` for
  `k = 1..count − 1`, at most 1000 copies per call. A copy duplicates its
  source's attributes (layer, name, colour, material, user strings). Group
  membership follows Rhino's Copy and Array commands: the copies made at one
  step get new groups of their own, one per source group. The result is a flat
  list of `{source_id, step_index, offset, id}` rows ordered by source, then
  step.
- `contour_curves` (`Functions/ContourCurves.cs`) intersects each surface,
  polysurface or extrusion with up to 200 parallel planes using
  `Intersection.BrepPlane` and adds the cuts as curves on the source's layer.
  The fragments of one source and plane are joined with `Curve.JoinCurves` at
  the model tolerance before they are counted, because a plane lying on a face
  returns that face's boundary in open pieces. A plane that misses a source is
  listed with an empty `curve_ids`; an open cut stays an open curve.
  `section_profile` remains the read-only way to measure a section.

See `docs/examples/typed-chimney-workflow.md` for the three chained.

### Schema Validation

`server/src/rhinomcp/validation.py` validates tool parameters against
`contracts/commands/` before a TCP send when validation is enabled.

Environment variable:

| Variable             | Default | Behavior                                                                      |
| -------------------- | ------- | ----------------------------------------------------------------------------- |
| `RHINO_MCP_VALIDATE` | `warn`  | `off`, `warn`, or `strict`. In strict mode, invalid params never reach Rhino. |

The contract test script is:

```bash
python contracts/test_schemas.py
```

## Python Server

Main file: `server/src/rhinomcp/server.py`

### Responsibilities

- Creates the MCP server: `mcp = RhinoMCPServer("RhinoMCP", lifespan=server_lifespan, instructions=SERVER_INSTRUCTIONS)`. `RhinoMCPServer` subclasses the SDK's `MCPServer` and re-raises tool failures as `ToolError`, because SDK 2.x otherwise reports only "Error executing tool <name>" to the client.
- Manages a persistent `RhinoConnection` to the plugin.
- Serializes concurrent tool calls with a socket send lock.
- Validates command params when `RHINO_MCP_VALIDATE` is not `off`.
- Provides actionable startup errors when Rhino or `mcpstart` is not running.
- Exposes RhinoScript documentation resources:
  - `rhinoscript://modules`
  - `rhinoscript://module/{module_name}`
  - `rhinoscript://function/{function_name}`

### Connection Settings

| Variable                 | Default           | Effect                                                                      |
| ------------------------ | ----------------- | --------------------------------------------------------------------------- |
| `RHINO_MCP_HOST`         | `127.0.0.1`       | TCP host. Non-loopback hosts are refused unless explicitly allowed.         |
| `RHINO_MCP_PORT`         | `1999`            | TCP port.                                                                   |
| `RHINO_MCP_ALLOW_REMOTE` | unset             | Set to `1` only if accepting unauthenticated remote command execution risk. |
| `RHINO_MCP_TIMEOUT`      | `15.0`            | Seconds to wait for Rhino's answer. Commands in `LONG_RUNNING_COMMANDS` (batches, Grasshopper build/solve, saving a copy) wait at least 60. |
| `RHINO_MCP_PERCEPTION`   | unset             | Set truthy to attach `_delta` (what changed) and `_health` (validity of created geometry) blocks to mutating-command results. |
| `RHINO_MCP_DEBUG`        | unset             | Enables verbose logging when truthy.                                        |
| `RHINO_MCP_LOG_LEVEL`    | `INFO` or `DEBUG` | Explicit Python logging level.                                              |

### Tool Registration

`server/src/rhinomcp/__init__.py` auto-imports all modules in
`server/src/rhinomcp/tools/` except files whose names start with `_`.

Each tool module registers functions with `@mcp.tool()` when imported. Most
wrappers are intentionally thin:

```python
@mcp.tool()
def gh_run_solution(ctx: Context, recompute: bool = True) -> Dict[str, Any]:
    return send_grasshopper_command("gh_run_solution", {"recompute": recompute})
```

This keeps Rhino and Grasshopper document logic in the C# plugin, where the
native APIs are available.

## Rhino Plugin

Main files:

- `plugin/RhinoMCPPlugin.cs`
- `plugin/RhinoMCPServer.cs`
- `plugin/RhinoMCPServerController.cs`
- `plugin/McpCommandAttribute.cs`
- `plugin/Functions/_Registry.cs`

### Lifecycle Commands

| Rhino command                | Purpose                                                               |
| ---------------------------- | --------------------------------------------------------------------- |
| `mcpstart`                   | Start the TCP listener on `127.0.0.1:1999`.                           |
| `mcpstop`                    | Stop the TCP listener.                                                |
| `mcpstatus`                  | Report listener status.                                               |
| `mcptest` / `MCPTestCommand` | Run in-Rhino handler tests, including Grasshopper tests when enabled. |
| `mcpversion`                 | Report plugin version.                                                |

### TCP Server

`RhinoMCPServer` listens on loopback, accepts TCP clients, parses JSON command
objects, and executes every command through `RhinoApp.InvokeOnUiThread(...)`.
This is required because RhinoCommon and Grasshopper document APIs must run on
Rhino's main thread.

### Wire Framing

Messages in both directions are length-prefixed: a 4-byte big-endian size
header followed by that many bytes of UTF-8 JSON. This makes message
boundaries exact, so pipelined commands and back-to-back responses cannot be
misread, and frames split across TCP segments are read until complete.

The plugin stays compatible with older unframed clients by sniffing the first
byte of each connection: bare JSON (`{` or whitespace) selects the legacy
unframed protocol for that connection, while a frame header's first byte is
always below those values (frame sizes are capped at 64 MB). The bundled
Python server always speaks the framed protocol and reports an actionable
error if it detects an unframed (pre-framing) plugin.

### Handler Dispatch

Dispatch is reflection based. `RhinoMCPFunctions.GetDispatchTable()` scans
public instance methods decorated with `[McpCommand("command_name")]`.

```csharp
[McpCommand("get_document_summary", ReadOnly = true)]
public JObject GetDocumentSummary(JObject parameters)
{
    ...
}
```

`ReadOnly = true` marks a command that does not change the document: the
dispatcher creates no Rhino undo record and `describe_capabilities` lists it as
read-only. `ManagesUndo = true` (undo, redo, undo groups) also skips the record,
for commands that handle undo records themselves, but they stay listed as
mutating.
Mutating commands are wrapped in `doc.BeginUndoRecord($"MCP: {cmdType}")`.
While an undo group is open (`begin_undo_group`), Rhino declines that record
(serial 0) and the command's changes land in the group's record; the dispatcher
ends only records Rhino actually opened.

To add a command, the implementation must stay in sync across:

1. `contracts/protocol.json`
2. `contracts/commands/<command>.json`
3. `server/src/rhinomcp/tools/<module>.py`
4. `plugin/Functions/<Feature>.cs` with `[McpCommand]`
5. Python tests, schema tests, and, where relevant, `MCPTestCommand`

## Command Surface

`contracts/protocol.json` defines 78 command types: 48 Rhino
commands and 30 Grasshopper commands.

### Rhino Commands

| Area                          | Commands                                                                                                                                              |
| ----------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Object creation and edits     | `create_object`, `create_objects`, `modify_object`, `modify_objects`, `delete_object`                                                                 |
| Object and document query     | `get_document_summary`, `get_objects`, `get_object_info`, `get_selected_objects_info`, `get_object_attributes`, `analyze_objects`, `measure_objects`, `section_profile`, `capture_viewport` |
| Object attributes             | `update_object_attributes`                                                                                                                            |
| Selection                     | `select_objects`                                                                                                                                      |
| Layers                        | `create_layer`, `delete_layer`, `get_or_set_current_layer`                                                                                            |
| Scripting and commands        | `run_command`, `get_commands`, `describe_capabilities`, `execute_rhinoscript_python_code`, `execute_rhinocommon_csharp_code`                          |
| Undo                          | `undo`, `redo`, `begin_undo_group`, `end_undo_group`                                                                                                  |
| Recovery after a timeout      | `get_last_change_result`                                                                                                                              |
| File delivery                 | `save_document_copy`                                                                                                                                  |
| Booleans                      | `boolean_union`, `boolean_difference`, `boolean_intersection`                                                                                         |
| Curves and generated geometry | `loft`, `extrude_curve`, `sweep1`, `offset_curve`, `pipe`, `project_curve`, `intersect_curves`, `split_curve`, `extrude_profile`, `array_linear`, `contour_curves`                                         |

### Grasshopper Commands

| Area                  | Commands                                                                                                                                          |
| --------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------- |
| Document and canvas   | `gh_create_document`, `gh_get_document_info`, `gh_get_canvas_state`, `gh_clear_canvas`                                                            |
| Component catalog     | `gh_search_components`, `gh_batch_search_components`, `gh_list_component_categories`, `gh_get_available_components`, `gh_get_component_type_info` |
| Canvas components     | `gh_list_components`, `gh_get_component_info`, `gh_add_component`, `gh_update_component`, `gh_delete_component`, `gh_layout_components`           |
| Connections           | `gh_connect_components`, `gh_disconnect_components`                                                                                               |
| Parameters and data   | `gh_set_parameter_value`, `gh_get_parameter_value`                                                                                                |
| Solutions             | `gh_run_solution`, `gh_expire_solution`                                                                                                           |
| Preview switch        | `gh_set_preview_enabled`                                                                                                                          |
| Batch graph workflows | `gh_build_graph`, `gh_mutate_graph`, `gh_get_graph`, `gh_clear_graph`                                                                             |
| Bake and save         | `gh_bake`, `gh_save_document`                                                                                                                     |

## Grasshopper Implementation

Grasshopper support is split across Python wrapper modules and C# partial
handler files. The C# side uses Grasshopper's native `GH_Document`,
`IGH_DocumentObject`, `IGH_Component`, `IGH_Param`, and special component types.

### Document Handling

`GetActiveGrasshopperDocument(...)` in `GrasshopperHelpers.cs` resolves the
active canvas document, falls back to the document server, and can create a new
document when the command allows it. Batch commands such as `gh_build_graph` and
`gh_mutate_graph` call it with `createIfMissing: true`.

If Rhino itself is not running or the TCP listener is not active, the Python
server returns guidance telling the user to start Rhino and run `mcpstart`.

### Component Lookup

`GrasshopperCatalog.cs` searches `Instances.ComponentServer.ObjectProxies`.
Lookup supports:

- Common aliases such as `Slider` -> `Number Slider` and `Add` -> `Addition`.
- Lookup by component GUID.
- Exact name and nickname matching.
- Partial name and nickname fallback.
- Suggestions when type lookup fails.
- A session-local `GhComponentProxyCache` keyed by normalized name or GUID.

### Component State

Grasshopper component responses include standard component metadata plus richer
state for controls where possible:

- Number sliders: value, min, max, decimals.
- Boolean toggles: value.
- Panels: content, size (`[width, height]`), `draw_paths`, `draw_indices`.
- Value lists: selected item state.
- Graph metadata: `alias`, `graph_id`, `role`.

The metadata is stored on Grasshopper document objects with keys:

- `rhinomcp.alias`
- `rhinomcp.graph_id`
- `rhinomcp.role`

This lets later commands find generated graph objects without relying only on
Rhino-generated GUIDs.

### Single-Operation Commands

Single-operation tools exist for straightforward edits and inspection:

- Add, update, delete, list, and inspect components.
- Connect and disconnect parameters.
- Set and read parameter values.
- Run or expire a solution.
- Lay out canvas objects.

These are useful for small interactions. For larger graph creation or iterative
edits, prefer the batch APIs below to avoid many slow UI-thread round trips.

### `gh_build_graph`

`gh_build_graph` creates a new graph in one command. It accepts:

- `components`: required list of component specs, each with an alias.
- `connections`: optional alias-based wiring.
- `values`: optional value updates for sliders, toggles, panels, value lists, or params.
- `preview_updates` and `preview_policy`: optional preview control.
- `groups`: optional Grasshopper groups/labels.
- `layout`: optional automatic canvas layout.
- `graph_id`: optional ownership tag.
- `recompute`: whether to solve once after construction.
- `rollback_on_error`: remove created objects if construction fails.

The response includes created component and group counts, aliases to instance
IDs, timing metrics, preview/layout results, a graph summary, and the graph id.

### `gh_mutate_graph`

`gh_mutate_graph` applies multiple edits to an existing or new graph in one
command. Supported operation names are:

- `create`
- `connect`
- `set`
- `update`
- `disconnect`
- `delete`
- `recompute`

It also supports:

- Alias and graph-id selectors.
- Preview policy for new and existing components. Its scope is resolved before
  any preview changes and never widens to the whole definition by itself;
  `auto_disable` runs after the solve, when the outputs hold their data.
- Groups and layout.
- Verification of outputs.
- `fail_on_verification_error`, which turns failed verification into a tool error.
- Timing metrics: mutation, solution, verification, and total duration.
- Pragmatic rollback for created objects, added/removed wires, and captured
  object state snapshots when `rollback_on_error` is true.

Grasshopper does not expose a database-style transaction. Rollback is therefore
best-effort and command-scoped. Deleting existing objects has limited rollback
semantics compared with reverting property and connection changes.

### Graph Discovery

`gh_get_graph` and `gh_clear_graph` operate by `graph_id`. They are intended for
generated graph lifecycle workflows where the assistant should inspect, update,
or remove only the graph it created without clearing unrelated user work.

## Rhino Geometry Implementation

### Create Object

`CreateObject.cs` supports core primitives and curves, including:

| Type       | Description                                               |
| ---------- | --------------------------------------------------------- |
| `POINT`    | Single point.                                             |
| `LINE`     | Two-point line.                                           |
| `POLYLINE` | Connected point sequence.                                 |
| `CIRCLE`   | Circle.                                                   |
| `ARC`      | Arc segment.                                              |
| `ELLIPSE`  | Ellipse.                                                  |
| `CURVE`    | Interpolated or control-point curve, depending on params. |
| `BOX`      | Box Brep.                                                 |
| `SPHERE`   | Sphere.                                                   |
| `CONE`     | Cone.                                                     |
| `CYLINDER` | Cylinder.                                                 |
| `SURFACE`  | Surface from a point grid.                                |

`_utils.cs` provides shared transform helpers used by creation and modification
commands. The typical transform order is translation, rotation, then scale.

### Advanced Geometry

Additional handlers cover booleans, curve projection/intersection/splitting,
loft/extrude/sweep/offset/pipe operations, object analysis, viewport capture,
and object attribute reads/writes.

### Serialization

`plugin/Serializers/Serializer.cs` converts Rhino objects to JSON, including:

- Object id, name, type, layer, and color.
- Bounding boxes.
- Geometry-specific data where supported.
- Attributes and user strings where requested.

## Security Model

The Rhino plugin listens on an unauthenticated loopback TCP socket. The Python
server refuses non-loopback `RHINO_MCP_HOST` values unless
`RHINO_MCP_ALLOW_REMOTE=1` is set.

High-risk commands include:

- `run_command`
- `execute_rhinoscript_python_code`
- `execute_rhinocommon_csharp_code`

These commands are powerful by design. They should only be exposed to trusted
local MCP clients.

## Testing

### Python Tests

Run from `server/`:

```bash
uv run pytest
uv run pytest tests/test_tools.py
uv run pytest --cov=rhinomcp --cov-report=term-missing
```

The Python tests mock the Rhino connection and assert the exact command names
and params sent by tool wrappers.

### Schema Tests

Run from the repo root:

```bash
python contracts/test_schemas.py
```

The schema tests cover valid and invalid payloads and check that command schemas
stay aligned with the protocol enum.

### Plugin Tests

`MCPTestCommand` exercises C# handlers inside Rhino. Grasshopper tests are
included in `plugin/Functions/TestGrasshopperFunctions.cs` and cover document
creation, component catalog, component CRUD, wiring, solving, graph build,
mutation, graph discovery/clear, layout, parameter values, and cleanup.

For visible Grasshopper inspection, the test command can leave generated test
objects on the canvas instead of clearing them.

## Build and Publishing

### Python Server

Run from `server/`:

```bash
uv venv
uv pip install -e ".[dev]"
uv run pytest
uv run ruff check src/rhinomcp
uv run ruff format src/rhinomcp --check
uv build
```

The package entry point is:

```text
rhinomcp = rhinomcp.server:main
```

Published installs are intended to run with:

```bash
uvx rhinomcp@latest
```

### Rhino Plugin

Run from the repo root:

```bash
dotnet restore plugin/rhinomcp.sln
dotnet build plugin/rhinomcp.sln --configuration Release
```

The Release build outputs the Rhino plugin under:

```text
plugin/bin/Release/net8.0/rhinomcp.rhp
```

On macOS, local install can use:

```bash
plugin/install.sh
```

or opt into the post-build copy target:

```bash
dotnet build plugin/rhinomcp.sln --configuration Release -p:CopyToRhinoPluginDir=true
```

### Release Workflows

| Workflow                                     | Purpose                                                         |
| -------------------------------------------- | --------------------------------------------------------------- |
| `.github/workflows/ci.yml`                   | Python tests, schema validation, lint, and plugin build checks. |
| `.github/workflows/mcp-server-publish.yml`   | Build and publish the Python package to PyPI.                   |
| `.github/workflows/rhino-plugin-publish.yml` | Build and publish the Yak package for Rhino Package Manager.    |

## Version compatibility

The server and the plugin are released together but update separately: `uvx
rhinomcp@latest` re-resolves on every client launch, while the Package Manager
updates the plugin on a Rhino restart. `RhinoConnection` therefore reads the
plugin's `describe_capabilities` answer once per socket and:

- logs a version-skew warning when the two versions differ (the
  `describe_capabilities` tool also reports `server_version`,
  `plugin_matches_server` and `update_advice`);
- refuses a command the plugin does not list, with update instructions, instead
  of forwarding it to a bare "Unknown command type" error;
- refuses a parameter registered in `PARAMS_SINCE` when it is actually used and
  the plugin predates it, because a plugin silently ignores parameters it does
  not know (an old plugin would return an uncapped sweep for `cap_planar_ends`).

When you add a parameter to an existing command, register it in `PARAMS_SINCE` in
`server.py` with the plugin version that introduces it and the value that means
"not used". When you add a command, register it in `COMMANDS_SINCE` so plugins too
old to report their command table are still refused with the right advice.

## Dependencies

### Python

Defined in `server/pyproject.toml`:

- Python `>=3.10`
- `mcp[cli]>=2.0.0,<3` (MCP Python SDK 2.x)
- Optional validation/dev: `jsonschema`, `pytest`, `pytest-cov`, `pytest-asyncio`, `ruff`

### C#

Defined in `plugin/rhinomcp.csproj`:

- Target framework: `net8.0`
- `RhinoCommon` `8.17.25066.7001`
- `Grasshopper` `8.17.25066.7001`
- `Newtonsoft.Json` `13.0.3`, pinned to the version Rhino 8 bundles; the plugin binds to Rhino's copy at runtime, so never compile against a newer one
- `Microsoft.CodeAnalysis.CSharp.Scripting` `4.8.0`
- `System.Drawing.Common` `8.0.0`

## Implementation Notes

- The Python server keeps one persistent TCP connection and serializes sends with
  a lock to avoid request/response interleaving.
- Rhino and Grasshopper operations run on Rhino's UI thread.
- Read-only C# commands should use `[McpCommand(..., ReadOnly = true)]`.
- Mutating C# commands get Rhino undo records automatically through the dispatcher.
- Batch Grasshopper APIs suppress intermediate round trips and solve once when
  `recompute` is true.
- `gh_build_graph` and `gh_mutate_graph` return timing metrics to make round-trip
  and solution performance visible.
- Generated Grasshopper graphs should use a `graph_id` so future commands can
  update or clear only the generated objects.
