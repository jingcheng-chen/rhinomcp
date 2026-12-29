<div align="center">

<img src="docs/assets/rhinomcp_logo.svg" alt="RhinoMCP Logo" width="140">

# RhinoMCP

**Control Rhino 3D and Grasshopper with AI, in plain language.**

RhinoMCP connects Rhino to AI agents through the [Model Context Protocol](https://modelcontextprotocol.io),
so assistants like Claude and Cursor can model geometry, read your document, and build
Grasshopper definitions for you, just by chatting.

[![PyPI](https://img.shields.io/pypi/v/rhinomcp?logo=pypi&logoColor=white&label=PyPI&color=3775A9)](https://pypi.org/project/rhinomcp/)
[![Rhino 8](https://img.shields.io/badge/Rhino-8-178600?logo=rhinoceros&logoColor=white)](https://www.rhino3d.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![MCP](https://img.shields.io/badge/MCP-Model_Context_Protocol-000000)](https://modelcontextprotocol.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

[Quick start](#quick-start) · [What it can do](#what-it-can-do) · [Usage](#usage) · [Examples](#example-prompts) · [Tool reference](#tool-reference)

**English** · [简体中文](README.zh-CN.md)

</div>

---

## Highlights

For development of the autonomous improvement experiments, start with the
[continuation guide](experiments/CONTINUE.md).

- Describe what you want and the assistant builds it in Rhino.
- It reads your document and can capture the viewport, so it works from what is actually on screen.
- It scripts Grasshopper for you: finding components, wiring them, setting sliders, and solving.
- A single plugin and a single config entry cover both Rhino and Grasshopper.
- When you need more control, it can run native Rhino commands, RhinoScript-Python, or RhinoCommon C#.

> [!NOTE]
> RhinoMCP targets **Rhino 8** on Windows and macOS.

## Demos

<table>
<tr>
<td width="50%" align="center">

[![Two-way interaction demo](docs/assets/demo2.jpg)](https://youtu.be/pi6dbqUuhI4)

**Two-way interaction:** the AI both creates and reads geometry.

</td>
<td width="50%" align="center">

[![Custom script demo](docs/assets/demo1.jpg)](https://youtu.be/NFOF_Pjp3qY)

**Custom scripts:** the AI writes and runs scripts inside Rhino.

</td>
</tr>
</table>

Prefer a walkthrough? Nate made a showcase and install [tutorial on YouTube](https://www.youtube.com/watch?v=z2IBP81ABRM).

## What it can do

### <img width="30" height="30" src="https://img.icons8.com/color/48/rhinoceros-6.png" alt="rhinoceros-6"/> Rhino

| Area                | What the AI can do                                                                                                                     |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| Create geometry     | Points, lines, polylines, circles, arcs, ellipses, curves, boxes, spheres, cones, cylinders, and surfaces, one at a time or in batches |
| Transform & edit    | Move, rotate, scale, recolor, rename, and delete objects                                                                               |
| Advanced modeling   | Loft, extrude, sweep, offset, pipe; boolean union, difference, and intersection                                                        |
| Curve operations    | Project, intersect, and split curves                                                                                                   |
| Layers & attributes | Create, delete, and switch layers; read and write object attributes                                                                    |
| Inspect & select    | Document summaries, object info, and filtered selection (by name, color, or category, with AND / OR logic)                             |
| See the model       | Capture the viewport so the AI gets visual feedback                                                                                    |
| Analyze             | Measure length, area, volume, bounding boxes, and more                                                                                 |
| Go deeper           | Run any Rhino command, execute RhinoScript-Python, or run RhinoCommon C#, with built-in RhinoScript docs lookup                        |

### <img width="30" height="30" src="https://img.icons8.com/officel/80/grasshopper.png" alt="grasshopper"/> Grasshopper

| Area              | What the AI can do                                                                                    |
| ----------------- | ----------------------------------------------------------------------------------------------------- |
| Find components   | Search the installed component library and inspect a component's inputs and outputs before placing it |
| Build canvases    | Add, position, lay out, update, and delete components                                                 |
| Wire it up        | Connect and disconnect parameters between components                                                  |
| Set & read values | Drive sliders, toggles, panels, and value lists; read structured data back out of outputs             |
| Solve             | Run the solution and surface runtime warnings and errors                                              |
| Build in one shot | Construct and wire a whole graph, or mutate an existing one, in a single batched operation            |

## Quick start

Three steps: install the Rhino plugin, connect your AI client, then start the bridge in Rhino.

### 1. Install the Rhino plugin

**Requirements:** Rhino 8.20 or later (Windows or Mac), running on .NET 8. The plugin is built only
for .NET 8 and Rhino 8.20 is the first release that uses it by default; older Rhino versions can't
load it.

In Rhino, open **Tools → Package Manager**, search for **`rhinomcp`**, and click **Install**. Restart Rhino.

<details>
<summary><code>mcpstart</code> is an unknown command</summary>

Package Manager installs the package even when Rhino can't load the plugin inside it, and Rhino
doesn't say why. If `mcpstart` is unknown after a restart:

1. Check **Tools → Options → Plug-ins** (Mac: **Rhino → Settings → Plug-ins**). If RhinoMCP is
   missing or not loaded, continue below.
2. Update Rhino 8 to the latest service release (**Help → Check for Updates**); `SystemInfo` shows
   your version, which must be 8.20 or later.
3. On Windows, run **`SetDotNetRuntime`**, choose **`NETCore`**, and restart Rhino. Rhino running on
   .NET Framework can't load the plugin. `SystemInfo` shows the runtime in use (it should say
   .NET 8).

</details>

### 2. Connect your AI client

#### Option A: ask your AI assistant to install it (recommended)

If you use an agentic assistant (Codex, Claude Code, Cursor, Cline, and the like), paste this prompt:

```
Please install https://github.com/jingcheng-chen/rhinomcp as a local MCP server named `rhino`.
```

#### Option B: Install the mcp server or manually edit the config yourself

**Codex**, in one command:

```bash
codex mcp add rhino --env RHINO_MCP_HOST=127.0.0.1 -- uvx rhinomcp@latest
```

**Claude Code**, in one command:

```bash
claude mcp add rhino -- uvx rhinomcp@latest
```

**ChatGPT:** use Codex for the local setup above. ChatGPT apps/MCP connectors currently connect
to remote MCP servers, not local stdio commands like `uvx rhinomcp`. If you want to build a
ChatGPT app around RhinoMCP, use ChatGPT developer mode with a remote or tunneled MCP endpoint.

You can also manually edit the config yourself:

```json
{
  "mcpServers": {
    "rhino": {
      "command": "uvx",
      "args": ["rhinomcp@latest"],
      "env": {
        "RHINO_MCP_HOST": "127.0.0.1"
      }
    }
  }
}
```

> [!IMPORTANT]
> The launcher `uvx` comes from [**uv**](https://docs.astral.sh/uv/). If you don't have it yet:
> macOS `brew install uv` · Windows `powershell -c "irm https://astral.sh/uv/install.ps1 | iex"`
>
> Run **only one** RhinoMCP server at a time (Codex, Claude, Cursor, etc. — not several at once).

<details>
<summary>Auto-restart the server with your AI client (optional)</summary>

To clean up a stale `rhinomcp` process each time your client launches:

**macOS / Linux**

```json
{
  "mcpServers": {
    "rhino": {
      "command": "sh",
      "args": ["-c", "killall rhinomcp 2>/dev/null; uvx rhinomcp@latest"]
    }
  }
}
```

**Windows**

```json
{
  "mcpServers": {
    "rhino": {
      "command": "cmd",
      "args": ["/c", "taskkill /F /IM rhinomcp.exe 2>nul & uvx rhinomcp@latest"]
    }
  }
}
```

</details>

### 3. Start the Rhino bridge

With Rhino open, type **`mcpstart`** in the command line. This starts the TCP bridge the server
connects to (`mcpstop` ends it). Run it once per Rhino session. To start it together with Rhino,
launch Rhino with `/runscript="_mcpstart"` on Windows or `open -a "Rhino 8" --args -runscript=_mcpstart`
on macOS.

`mcpstatus` prints the port, the document and the connected clients. On Windows, `mcpwindow` opens
the tray window that lists every running Rhino (see "Several Rhino instances at once").

<details>
<summary>Several Rhino instances at once</summary>

Each Rhino runs its own bridge on its own port. Without a port, `mcpstart` takes the first free one
from 1999 to 2008, so the first Rhino keeps 1999 and the next one gets 2000. To pin a port, use
`-mcpstart Port=2000` (in a startup macro: `_-mcpstart _Port=2000 _Enter`), or start Rhino with the
`RHINO_MCP_PORT` environment variable set. The port appears in the command line, in `mcpstatus`
and, on Windows, at the start of the window title (`[MCP:2000] Rhinoceros 8`).

Give the MCP client one server entry per instance, differing only in `RHINO_MCP_PORT`:

```json
{
  "mcpServers": {
    "rhino":   { "command": "uvx", "args": ["rhinomcp"], "env": { "RHINO_MCP_PORT": "1999" } },
    "rhino-2": { "command": "uvx", "args": ["rhinomcp"], "env": { "RHINO_MCP_PORT": "2000" } }
  }
}
```

If the port is taken, `mcpstart` says so and starts nothing rather than reaching the wrong Rhino.

On Windows, `mcpstart` also puts a RhinoMCP icon in the notification area. One icon serves every
Rhino: click it (or run `mcpwindow`) for a list of the running instances with their port, the MCP
entry that reaches each one (read from `~/.claude.json`), the open Rhino and Grasshopper documents,
and the connected clients with their latest command. Clicking an instance brings that Rhino to the
front. Each Rhino writes its state to `%LOCALAPPDATA%\RhinoMCP\instances`; the icon goes away once
no Rhino runs a server.

</details>

### Staying up to date

RhinoMCP has three parts that update separately:

- **Python server.** `uvx rhinomcp@latest` asks PyPI for the newest release every time your
  client starts the server; plain `uvx rhinomcp` keeps the first version it downloaded. If you
  work offline, install it once with `uv tool install rhinomcp` and run `uv tool upgrade rhinomcp`
  when convenient.
- **Rhino plugin.** Installed through the Package Manager, Rhino checks for updates at startup and
  installs them when "Automatically update packages when Rhino starts" is enabled; the new version
  loads on the next restart. A plugin installed by dragging a `.rhp` into Rhino is not updated.
- **AI client.** It reads the tool list when it launches the server, so restart the client (or
  reconnect the server) after an update.

The server reads the plugin's version when it connects and warns in its log when the two differ.
A tool that needs a newer plugin fails with an update instruction instead of silently doing
something else, and `describe_capabilities` reports both versions.

### Check your setup: `rhinomcp doctor`

`rhinomcp doctor` runs in a terminal, without an AI client. It checks the launch command your
client is configured with and the Rhino bridge the server would connect to. It reads only: it never
runs the launch command, and it sends Rhino two read-only commands. It also asks PyPI and Yak for
the newest published server and plugin versions. `--offline` skips those two lookups.

Put the launch command from your client config after `--`.

```bash
# Packaged server
uvx rhinomcp@latest doctor -- uvx rhinomcp@latest

# Source checkout (for example a Codex entry that uses uv --directory)
uv --directory /path/to/rhinomcp/server run rhinomcp doctor -- uv --directory /path/to/rhinomcp/server run rhinomcp
```

The endpoint comes from `RHINO_MCP_HOST` and `RHINO_MCP_PORT`, the same way the server reads
them. Set them the way your client config does when it uses a port other than 1999. `--json`
prints one JSON object for scripts. `--timeout SECONDS` limits the connect, each read and each
release lookup (default 3). The exit status is 1 when a check fails and 0 otherwise.

| Check | Code | Meaning |
| --- | --- | --- |
| launch | `launch_ok` | The executable and any `--directory` / `--project` path exist. |
| launch | `launch_executable_not_found` | The executable is not on `PATH`, or its path is not an executable file. Fix the command in the client config or install it. |
| launch | `launch_directory_not_found` | A `--directory` or `--project` path does not exist. The client config points at a moved or deleted checkout. |
| bridge | `bridge_ok` | A RhinoMCP bridge answers at the endpoint. |
| bridge | `bridge_unreachable` | Nothing listens at the endpoint. Open a Rhino document, run `mcpstart`, and confirm the port with `mcpstatus`. |
| bridge | `bridge_not_rhinomcp` | Something listens there, but it is not RhinoMCP. Check `mcpstatus` for Rhino's real port. |
| versions | `versions_match` | Server and plugin have the same version. |
| versions | `version_skew` | Warning. The versions differ. The fix line names the side to update. |
| versions | `version_unknown` | Warning. One side did not report a version. |
| document | `document_ok` | The document the bridge reaches: its name or `untitled document`, and its object count. |
| document | `document_unavailable` | The document could not be read. A warning when the plugin is too old to report it, otherwise a failure. |
| server_release, plugin_release | `release_current` | The installed version is the newest published one. |
| server_release, plugin_release | `release_available` | Warning. A newer release is published. The fix line says how to update. |
| server_release, plugin_release | `release_unknown` | Warning. PyPI or Yak could not be read, or the installed version is unknown. |

The versions, document and plugin_release checks appear only when the bridge check passes.
Warnings never change the exit status.

Smoke check against a live Rhino:

1. Open Rhino with a document and run `mcpstart`.
2. Run `rhinomcp doctor`. Expect `[ok] bridge` and a document line such as
   `[ok] document: untitled document, 0 objects`.
3. Run `mcpstatus` in Rhino. Its `listening on host:port` must match the endpoint in the first
   line of the doctor output.
4. Run `mcpstop`, then run `rhinomcp doctor` again. Expect `[fail] bridge` with the code
   `bridge_unreachable` (shown by `--json`) and exit status 1.

### Uninstall

1. In Rhino, open **Tools → Package Manager**, find **`rhinomcp`** under the installed packages, and
   uninstall it. Restart Rhino.
2. Remove the `rhino` entry from your AI client's MCP configuration (Codex: `codex mcp remove rhino`).
3. If you installed the server with `uv tool install`, run `uv tool uninstall rhinomcp`.
4. On Windows, delete `%LOCALAPPDATA%\RhinoMCP` if it is still there. It holds only status files.

### Claude Code plugin (optional)

This repository is also a Claude Code plugin marketplace. The `rhinomcp` plugin adds three agents
(`rhino-modeler`, `rhino-inspector` and `grasshopper-builder`) and two commands: `/scene`
summarizes the open document and `/snapshot [display mode]` captures the viewport and reports what
it shows.

```bash
claude plugin marketplace add jingcheng-chen/rhinomcp
claude plugin install rhinomcp@rhinomcp
```

Inside a Claude Code session the same steps are `/plugin marketplace add jingcheng-chen/rhinomcp`
and `/plugin install rhinomcp@rhinomcp`. The plugin does not start the MCP server: configure it
as `rhino` as described in step 2 above, since the agents call tools named `mcp__rhino__*`.

## Usage

With the bridge running and your client connected, you'll see the RhinoMCP tools. From there, just
chat: ask the assistant to model something, inspect your scene, or build a Grasshopper graph.

<img src="docs/assets/rhino_plugin_instruction.jpg" alt="mcpstart in the Rhino command line"></td>
<img src="docs/assets/claude_example.jpg" alt="RhinoMCP tools in Claude"></td>

For Grasshopper, you only need Rhino open with `mcpstart` running. The assistant can open or create
the Grasshopper document itself, then build the definition. For example: _"create a point attractor
pattern with cylinders that have different heights."_

<details>
<summary>One undo step for a multi-step change</summary>

Rhino records one undo step per tool call, so taking back an agent's work can take many presses of
Undo. Between `begin_undo_group` and `end_undo_group`, every change to the document is one undo step,
listed as `MCP: <name>`. An agent can call the two tools around a multi-step edit. A host that knows
where an agent turn starts and ends can send the same commands over the bridge itself, each as one
length-prefixed frame (see `contracts/README.md`). Put the same `"session"` string on every envelope
so the group stays the host's across reconnects; without one the group belongs to the connection and
ends when it closes:

```json
{"type": "begin_undo_group", "params": {"name": "Agent turn: build the chair"}, "session": "host-7f3a"}
{"type": "end_undo_group", "params": {}, "session": "host-7f3a"}
```

Groups do not nest. While one is open, `undo` and `redo` are refused, and edits the user makes in
Rhino or another client makes join the group. The plugin ends a group by itself after
`idle_timeout_seconds` (default 120) without a command from the client that began it, when a client
without a session disconnects, or when the document is closed or another document becomes active;
the owner's next change then carries an `_undo_group` block saying so. `end_undo_group` with
`force: true` ends a group whose client is gone.

</details>

<details>
<summary>Save the model as a file</summary>

`save_document_copy` writes a `.3dm` copy of the open document and reads the saved file back, so
the assistant can hand over a file and say what is in it. It works with the script tools disabled.
The document in Rhino keeps its own path, name and selection.

```json
{"type": "save_document_copy", "params": {"path": "/Users/ada/Models/bracket.3dm"}}
```

```json
{
  "path": "/Users/ada/Models/bracket.3dm",
  "overwritten": false,
  "file_size_bytes": 170345,
  "archive": {"units": "Millimeters", "file_version": 8, "object_count": 3, "counts_by_type": {"BREP": 1, "SURFACE": 1, "CURVE": 1}},
  "geometry_validity": {"valid_count": 3, "invalid_count": 0, "invalid_object_ids": [], "invalid_ids_truncated": false}
}
```

`path` is an absolute path on the machine Rhino runs on. That is not your MCP client's machine when
`RHINO_MCP_HOST` points to another host. The folder must exist. An existing file is kept and the
call is refused unless you pass `overwrite: true`. The copy is written beside the destination and
moved into place only after it reads back, so a failed save leaves an existing file unchanged.

</details>

<details>
<summary>Hollow extrusions, arrays and contours without a script</summary>

Three typed tools cover steps an assistant would otherwise write Rhino Python for. Each one checks
its inputs before it adds anything, returns the ids of what it made, and is one undo step.

- `extrude_profile` extrudes an outer curve and any number of inner curves into one closed solid
  whose openings run its whole length. `extrude_curve` still handles a single curve.
- `array_linear` copies objects at equal steps along a vector. `count` includes the originals, and
  the result maps every copy to its source and step. At most 1000 copies per call.
- `contour_curves` cuts surfaces and solids with up to 200 parallel planes and adds the cuts as
  curves. A plane that misses an object comes back empty, not as an error. `section_profile` still
  measures a section without adding anything.

```json
{"type": "extrude_profile", "params": {"outer_curve_id": "<outer>", "inner_curve_ids": ["<flue_a>", "<flue_b>"], "direction": [0, 0, 1], "length": 2400}}
{"type": "array_linear", "params": {"object_ids": ["<shaft>"], "step": [3000, 0, 0], "count": 3}}
{"type": "contour_curves", "params": {"object_ids": ["<shaft>"], "origin": [0, 0, 300], "normal": [0, 0, 1], "spacing": 600, "count": 4}}
```

[docs/examples/typed-chimney-workflow.md](docs/examples/typed-chimney-workflow.md) walks through
the three chained, with the results to expect.

</details>

## Example prompts

> Create 6×6×6 boxes on a 10-unit grid from the origin, sizes ramping from 1 to 5,
> with a blue-to-red gradient color based on size. Use RhinoScript Python.

> Make a Rhinoceros animal out of cubic blocks in cartoon colors. Then change its head to red,
> and rotate the selected object 90° around the Z axis.

> Create a point attractor pattern in Grasshopper: a grid of cylinders whose heights change with
> their distance from an attractor point, with a slider to move the point.

## Tool reference

<details>
<summary><b>Rhino tools</b></summary>

| Tool                                                                                                          | Purpose                                                |
| ------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------ |
| `create_object` / `create_objects`                                                                            | Create one or many objects                             |
| `modify_object` / `modify_objects`                                                                            | Transform or edit one or many objects                  |
| `delete_object`                                                                                               | Delete an object                                       |
| `boolean_union` / `boolean_difference` / `boolean_intersection`                                               | Boolean operations                                     |
| `loft` / `extrude_curve` / `sweep1` / `offset_curve` / `pipe`                                                 | Advanced surface and solid modeling                    |
| `extrude_profile`                                                                                             | Extrude a planar profile with holes into one closed solid |
| `array_linear`                                                                                                | Copy objects at equal steps along a vector             |
| `contour_curves`                                                                                              | Add section curves at a stack of parallel planes       |
| `project_curve` / `intersect_curves` / `split_curve`                                                          | Curve operations                                       |
| `analyze_objects`                                                                                             | Measure length, area, volume, bounding boxes, and more |
| `select_objects`                                                                                              | Select by ids, layer, type, hidden, locked, name, color, custom attributes; AND / OR |
| `get_objects`                                                                                                 | List by ids, layer, type, bbox or selection; hidden and locked switches; paged |
| `get_object_info` / `get_selected_objects_info`                                                               | Query objects                                          |
| `get_object_attributes` / `update_object_attributes`                                                          | Read and write object attributes                       |
| `create_layer` / `delete_layer` / `get_or_set_current_layer`                                                  | Layer management                                       |
| `get_context`                                                                                                 | Bounded snapshot: units, layer, selection, camera      |
| `get_document_summary`                                                                                        | Overview of the current document                       |
| `capture_viewport`                                                                                            | Image + metadata; display mode, camera, framing, JPEG |
| `set_camera`                                                                                                  | Set camera location, target, up, lens, projection      |
| `zoom_to`                                                                                                     | Frame all, the selection, object ids or a layer        |
| `run_command`                                                                                                 | Run any native Rhino command                           |
| `execute_rhinoscript_python_code`                                                                             | Execute RhinoScript-Python                             |
| `execute_rhinocommon_csharp_code`                                                                             | Execute RhinoCommon C#                                 |
| `search_rhinoscript_functions` / `get_rhinoscript_docs` / `list_rhinoscript_modules` / `get_module_functions` | RhinoScript API docs lookup                            |
| `get_commands`                                                                                                | List available commands                                |
| `undo` / `redo`                                                                                               | Undo and redo                                          |
| `begin_undo_group` / `end_undo_group`                                                                         | Make several edits one undo step                       |
| `get_last_change_result`                                                                                      | What your last change did, after a timeout             |
| `save_document_copy`                                                                                          | Save a verified `.3dm` copy to a path on the Rhino host |

</details>

<details>
<summary><b>Grasshopper tools</b></summary>

| Tool                                                                  | Purpose                                           |
| --------------------------------------------------------------------- | ------------------------------------------------- |
| `gh_create_document` / `gh_get_document_info` / `gh_get_canvas_state` | Document and canvas inspection                    |
| `gh_search_components` / `gh_batch_search_components`                 | Search the component library                      |
| `gh_list_component_categories` / `gh_get_available_components`        | Browse installed components                       |
| `gh_get_component_type_info` / `gh_get_component_info`                | Inspect a component type or instance              |
| `gh_list_components`                                                  | List components on the canvas                     |
| `gh_add_component` / `gh_update_component` / `gh_delete_component`    | Add, update, or delete components                 |
| `gh_layout_components`                                                | Auto-lay-out the canvas                           |
| `gh_clear_canvas`                                                     | Clear the canvas                                  |
| `gh_connect_components` / `gh_disconnect_components`                  | Wire or unwire parameters                         |
| `gh_set_parameter_value` / `gh_get_parameter_value`                   | Drive inputs, read outputs                        |
| `gh_run_solution` / `gh_expire_solution`                              | Solve or expire the solution                      |
| `gh_set_preview_enabled`                                              | Switch the whole definition's preview on or off   |
| `gh_build_graph` / `gh_mutate_graph`                                  | Build or mutate a whole graph in one batched call |
| `gh_get_graph` / `gh_clear_graph`                                     | Inspect or clear objects by graph id              |
| `gh_bake`                                                             | Add an output's geometry to the Rhino document    |
| `gh_save_document`                                                    | Save a verified `.gh` copy to a path on the Rhino host |

</details>

## How it works

```
AI client ──MCP (stdio)──► rhinomcp (Python) ──TCP 127.0.0.1:1999──► Rhino plugin ──► Rhino + Grasshopper
```

1. `server/`: a Python [MCP](https://modelcontextprotocol.io) server (official Python SDK 2.x) that exposes each tool and forwards it to Rhino.
2. `plugin/`: a RhinoCommon C# plugin that runs a TCP listener inside Rhino and executes commands on the main thread. Start and stop it with the `mcpstart` / `mcpstop` Rhino commands.
3. `contracts/`: JSON Schema definitions that keep the wire protocol between the two tiers in sync.

`IMPLEMENTATION.md` has a deeper tour of the code.

## Security

The Python server and the Rhino plugin talk over an unauthenticated TCP loopback link
(`127.0.0.1:1999`). Tools such as `run_command`, `execute_rhinoscript_python_code`, and
`execute_rhinocommon_csharp_code` give the model an open execution surface inside Rhino. This is
fine for local agent use. Do not expose it beyond the loopback interface without adding
authentication.

See [SECURITY.md](SECURITY.md) for the full threat model and how to report a vulnerability.

<details>
<summary>Operator switches (environment variables)</summary>

| Variable                       | Default     | Effect                                                                        |
| ------------------------------ | ----------- | ----------------------------------------------------------------------------- |
| `RHINO_MCP_HOST`               | `127.0.0.1` | Connect target. Refuses non-loopback hosts unless `RHINO_MCP_ALLOW_REMOTE=1`. |
| `RHINO_MCP_PORT`               | `1999`      | TCP port. Also read by `mcpstart` in Rhino.                                   |
| `RHINO_MCP_ENABLE_RUN_COMMAND` | `1`         | Set `0` to disable the `run_command` tool.                                    |
| `RHINO_MCP_ENABLE_RHINOSCRIPT` | `1`         | Set `0` to disable RhinoScript-Python execution.                              |
| `RHINO_MCP_ENABLE_CSHARP`      | `1`         | Set `0` to disable RhinoCommon C# execution.                                  |
| `RHINO_MCP_VALIDATE`           | `warn`      | Pre-flight schema validation: `off` / `warn` / `strict`.                      |
| `RHINO_MCP_TIMEOUT`            | `15.0`      | Seconds to wait for Rhino's answer. Batch and Grasshopper build/solve tools wait at least 60. |
| `RHINO_MCP_DEBUG`              | `0`         | Verbose logging.                                                              |

</details>

## Code signing policy

Windows releases are not signed yet. We are applying to the SignPath Foundation, and this policy
applies to signed releases once the project is accepted:

Free code signing provided by [SignPath.io](https://about.signpath.io/), certificate by
[SignPath Foundation](https://signpath.org/).

- **What is signed:** `rhinomcp.rhp` and `RhinoMCPTray.exe`, built from this repository by GitHub
  Actions. Third-party libraries in the package keep their own publishers' signatures.
- **Committers and reviewers:** [Jingcheng Chen](https://github.com/jingcheng-chen), who reviews
  every outside contribution before it is merged.
- **Approvers:** [Jingcheng Chen](https://github.com/jingcheng-chen), who approves each release
  before it is signed.

**Privacy:** This program will not transfer any information to other networked systems unless
specifically requested by the user or the person installing or operating it. RhinoMCP has no
telemetry. The AI client you connect receives the results of the tools it calls, which can include
model data and viewport images, and handles them under its own provider's privacy policy.
`rhinomcp doctor` asks PyPI and the Rhino package server for the latest version numbers.

## For developers

<details>
<summary>Build, test, and publish</summary>

**Python server** (run from `server/`)

```bash
uv venv && uv pip install -e ".[dev]"   # set up
uv run pytest                            # run tests (no Rhino needed; uses a mock server)
uv run ruff check src/rhinomcp           # lint
uv run python ../contracts/test_schemas.py   # validate JSON schemas
uv build && uv publish                   # publish to PyPI
```

**C# plugin**

```bash
dotnet restore plugin/rhinomcp.sln
dotnet build plugin/rhinomcp.sln --configuration Release
```

To try a plugin you built yourself, first uninstall the RhinoMCP package in Package Manager, then
drag `plugin/bin/Release/net8.0/rhinomcp.rhp` into a Rhino window, or install it
from the Plug-ins page in Rhino's options. Restart Rhino and run `mcpstart`.

Publishing is only for the package owner: build in Release, copy `manifest.yml` into
`bin/Release`, then run `yak build` and `yak push rhinomcp_xxxx.yak`. On a fork, `yak push` fails
with 403 because the `rhinomcp` package name belongs to its owner; you don't need it to build or
use the plugin.

</details>

## Contributing

Contributions are welcome. Feel free to open an issue or submit a pull request.

## Disclaimer

This is a third-party integration and is not made by McNeel. Built by
[Jingcheng Chen](https://github.com/jingcheng-chen).

## Star history

[![Star History Chart](https://api.star-history.com/svg?repos=jingcheng-chen/rhinomcp&type=Date)](https://www.star-history.com/#jingcheng-chen/rhinomcp&Date)

### Modeling guidance distributed with the server

The Python package includes reusable guidance for transforms, planar regions,
organization, verification and recovery. Use `get_modeling_guidance("overview")`,
the `asset_general_strategy` MCP prompt, or the `rhinomcp://guidance/{topic}` resource.
Essential tool semantics stay in tool descriptions. No local experiment folder or
separate skill is needed. See [packaged guidance](server/README.md#bundled-modeling-guidance)
for available topics and release details.
