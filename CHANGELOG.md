# Changelog

Server and plugin share one version. Update them together: the server sends
commands the matching plugin understands, and an older plugin silently ignores
parameters it does not know.

## 0.5.5 — unreleased

### Plugin and server

- `loft` takes `cap_planar_ends`, like `sweep1`: closed section curves become
  a closed solid in one call. If a result cannot be made a valid solid the
  command fails and adds nothing. A plugin older than 0.5.5 would ignore the
  parameter, so the server refuses it there with update advice.
- `execute_rhinocommon_csharp_code` takes `validate_only`, which compiles the
  script and reports its errors without running it, and `rollback_on_error`,
  which undoes a script's document changes when it throws. A script cannot be
  rolled back inside an undo group, so there the call is refused before
  anything runs. A plugin older than 0.5.5 would ignore both and run the
  script, so the server refuses them there with update advice.
- A failed C# script reports the `phase` it failed in (`compile` or
  `runtime`), the `line` and `column` in the script, and every inner exception.
- `capture_viewport` takes `isolate_object_ids`: only those objects are drawn,
  for a part that others cover. Nothing in the document changes: no undo
  step, no selection change, no modified flag. `visible_object_count` then
  counts the isolated objects in the picture.
- `gh_capture_preview` takes `isolate`, which draws only the objects named by
  `graph_id` or `targets`. The capture now leaves the viewport as it was, and
  it shows the preview even when the user has switched it off in Grasshopper.
- `capture_viewport` with `frame_object_ids` or `frame_bbox` now shows what it
  was told to frame. Away from the origin it aimed beside the object, often
  far enough to miss it. `gh_capture_preview` fits the preview to the
  picture's proportions, where a preview wider than the picture was cut off.
- `visible_object_count` in `capture_viewport` counts for the camera of the
  picture. It used to answer for the view on screen, so a capture with
  `zoom_to_fit` or its own camera could report 1 with every object in sight.
- `modify_object` and `modify_objects` apply `visible`. It was in the schema
  and did nothing. Hiding a locked object is refused, since Rhino cannot do
  it, and the error says how to unlock it.
- `get_context` and `get_document_summary` report `hidden_object_count`:
  objects that are hidden or on a hidden layer, which `object_count` and the
  bounding box leave out.
- `gh_bake` adds what one Grasshopper output holds to the Rhino document, as
  one undo step: every item of a list or data tree, on a given layer, with a
  name and an optional color. It bakes whatever Grasshopper itself can bake,
  points and SubDs included. Null and invalid items are skipped and counted.
  An output that holds numbers or other data is refused before anything is
  added.
- `gh_save_document` saves a copy of the open definition to a `.gh` file. Like
  `save_document_copy` it writes beside the destination, reads the file back
  and only then moves it into place, and it keeps an existing file unless
  `overwrite` is true. The open definition keeps its path and its unsaved
  changes.
- A Grasshopper Curve, Brep, Surface, Mesh or Geometry input takes Rhino
  objects as its value: `{"kind": "rhino_id", "id": "<guid>"}` or a list of
  them, in `gh_set_parameter_value`, `gh_add_component`, `gh_build_graph` and
  `gh_mutate_graph`. The geometry is copied, and a trimmed face stays trimmed.
  A value of the wrong kind is refused before the input or its wires change.
- `preview_policy` in `gh_build_graph` and `gh_mutate_graph` has three more
  modes: `exclude`, `all` and `none`. `scope` also takes `graph`, `touched` or
  `document`, and `auto_disable` hides objects with many items or a given
  output type once the graph is solved. A policy whose scope is empty is
  refused; `only` used to show its targets there and hide nothing. A rolled
  back call restores the previews it changed.
- `gh_set_preview_enabled` switches the preview of the whole definition off and
  on, for a heavy solve. The `visibility` block of the Grasshopper tools says
  when it is off. Its `rhino_document_object_count` no longer includes deleted
  objects that can still be undone.
- `gh_get_parameter_value` and the output checks of `gh_mutate_graph` describe
  geometry well enough to accept it: bounding box and validity, volume and
  naked edges of a Brep, area of a surface, planarity and degree of a curve.
  Only the first 10 items are measured. `expect_solid` and `expect_all_solid`
  no longer fail on the output of a box component.
- `gh_mutate_graph` lists its operations, and an unknown one is answered with
  that list.

## 0.5.4 — unreleased (prepared 2026-12-24)

Fixes for calls that failed or hung. The two `all` selectors work again in a
document that holds hidden or deleted objects, and `run_command` no longer
leaves Rhino waiting at a prompt nobody answers or types into a command the
user is running. `create_objects` now returns the ids of what it made, and
bounding boxes are shorter.

### Plugin (`rhinomcp` on Yak)

- `delete_object` with `all: true` works in a document that holds a hidden
  object, or an object that was deleted and can still be undone. Since 0.5.2
  it failed there with "Object reference not set to an instance of an object"
  and deleted nothing. That covers any document where an object was deleted or
  a creation was undone. Hidden objects stay in place like locked ones and are
  counted in `skipped_count`.
- `modify_objects` with `all: true` no longer counts a failure, "Object not
  found", for each deleted object that can still be undone. It modifies the
  same objects as before, hidden and locked ones included.
- Both commands read the object table through LINQ, which treats it as a
  list: its count includes deleted objects that are still undoable, and its
  indexer returns null for those and for hidden objects. Both now enumerate
  the objects the way `get_objects` does with `include_hidden`.
- `mcptest` covers that enumeration with a normal, a hidden and a deleted
  object.
- Bounding boxes in answers (`get_objects`, `get_object_info`,
  `create_object`, `modify_object`, `analyze_objects`, `get_document_summary`,
  boolean previews) are rounded to six decimals, and a value that rounds to -0
  is written as 0. A listing of 50 transformed boxes is 18% shorter.
  `bbox_filter` in `get_objects` allows for the rounding, so a point or a flat
  curve is still found by the box it reported.
- `run_command` cancels a command that has waited at a prompt for one second
  and answers `success: false` with `cancelled_at_prompt`, the prompt and its
  options. Before, the caller got a timeout and Rhino stayed inside the
  command. A command that computes is left alone, however long it takes. The
  rest of the command string does not run, and redraw is switched back on in
  case the string had turned it off.
- A command string that contains `_Pause` is not cancelled: `_Pause` hands
  the prompt to the user, who can click or type the input in Rhino.
- `run_command` is refused while another command runs in Rhino, and the error
  names that command. Before, it answered `success: true` at once and Rhino
  passed the string to the running command as typed input: with the user in
  the middle of Line, two `_-Point` calls made no points and set the two ends
  of the user's line. Transparent commands such as `'_Zoom` are refused too,
  because Rhino runs them only after the answer.

### Server (`rhinomcp` on PyPI)

- The `delete_object` description and the message of a delete-all result say
  that hidden objects, like locked ones, stay in place and are counted in
  `skipped_count`. The message used to call every skipped object locked.
- `create_objects` answers with one line per created object: its position in
  the list, its name and its id, so the next call can use the ids without
  listing the document. A partial success lists the created objects after the
  errors. Above 50 created objects the ids are left out and the answer points
  at `get_objects`.
- `run_command` names the prompt a cancelled command stopped at and says to
  put every input in the command string. Its description explains `_Pause` and
  the refusal while another command runs.

## 0.5.3 — unreleased (prepared 2026-12-22)

Saving the model as a file without a script. An agent can now deliver a `.3dm`
and check what is in it with script execution disabled. Three typed modeling
tools replace scripts for hollow extrusions, linear arrays and contour curves.
Everything is additive; against a plugin older than 0.5.3 the server refuses
the new commands with update advice.

### Server (`rhinomcp` on PyPI)

- New `save_document_copy` tool (#111): writes a `.3dm` copy of the active
  document to an absolute `path` and verifies it by reading the saved archive
  back. The path is local to the machine Rhino runs on, which is not the MCP
  client's machine when `RHINO_MCP_HOST` points elsewhere. An existing file is
  kept and the call refused unless `overwrite` is true. Annotated not
  read-only and destructive, because `overwrite` can replace a file. Requires
  plugin 0.5.3.
- The result has `path`, `overwritten`, `file_size_bytes`, an `archive` block
  read back from the file (`units`, `file_version`, `object_count`,
  `counts_by_type`) and a separate `geometry_validity` block (`valid_count`,
  `invalid_count`, at most 50 `invalid_object_ids`, `invalid_ids_truncated`).
  An archive can read back fine and still hold invalid geometry. Open curves
  and open surfaces are valid.
- `save_document_copy` waits at least 60 seconds, like the other long-running
  commands. It is never retried after a dropped connection: a second save
  without `overwrite` would be refused by the file the first one wrote. Its
  `timeout` error does not point at `get_last_change_result`, which does not
  report saves.
- New `extrude_profile` tool (#110): extrudes an outer closed curve and any
  number of inner closed curves into one closed solid whose openings run its
  whole length. Takes `direction` (need not be a unit vector) and a positive
  `length`; the source curves are kept. Returns `id`, `is_solid`,
  `face_count`, `inner_loop_count`, `extrusion_vector` and `volume`.
  `extrude_curve` and `create_planar_region` are unchanged.
- New `array_linear` tool (#110): copies objects at `k × step` for
  `k = 1..count − 1`, where `count` includes the originals. At most 1000
  copies per call (objects × (`count` − 1)). Returns `copies`, a flat list of
  `{source_id, step_index, offset, id}` ordered by source, then step.
- New `contour_curves` tool (#110): cuts surfaces, polysurfaces and extrusions
  with 1 to 200 parallel planes at `origin + k × spacing × unit normal` and
  adds the cuts as curves. Returns, per source, every plane with its `index`,
  `offset`, `curve_ids`, `closed_count` and `open_count`; a plane that misses
  the source has an empty `curve_ids`. `section_profile` is unchanged and
  still adds nothing.
- The three tools refuse obvious mistakes without a round trip: a vector that
  is not three finite numbers, a zero `direction`, `step` or `normal`, a
  non-positive `length` or `spacing`, a `count` out of range, repeated ids and
  an array over the copy limit. All three are annotated not read-only and not
  destructive. Require plugin 0.5.3.
- `array_linear` and `contour_curves` wait at least 60 seconds, like the other
  commands whose work grows with their input.
- Modeling guidance: `overview` names the three tools and when to prefer them
  to a script, and `planar_regions` says to use `extrude_profile` for a solid
  with openings. `guidance_version` is now 4.
- New example, `docs/examples/typed-chimney-workflow.md`: profile curves,
  `extrude_profile` with two holes, `array_linear`, `contour_curves`, with no
  script.
- New `rhinomcp doctor` command (#112): a setup preflight that runs in a
  terminal, without an MCP client. `rhinomcp doctor -- <launch command>`
  checks the client's launch command without running it: the executable must
  resolve (`launch_executable_not_found`), and a `--directory` or `--project`
  path must exist (`launch_directory_not_found`). It then probes the
  configured endpoint with a bounded, read-only exchange and tells apart
  nothing listening (`bridge_unreachable`), another program on the port
  (`bridge_not_rhinomcp`) and a RhinoMCP bridge. For a bridge it reports
  version skew and the document it reaches, including an untitled or empty
  one. It also compares the installed server with the newest release on PyPI
  and the connected plugin with the newest on Yak (`release_available` is a
  warning); `--offline` skips both lookups. `--json` prints the same checks
  with stable codes. A failed check exits with status 1. Normal server startup
  is unchanged.
- Version tables: `save_document_copy`, `extrude_profile`, `array_linear` and
  `contour_curves` in `COMMANDS_SINCE`.
- `gh_get_parameter_value` and `gh_set_parameter_value` no longer send the
  default `output_index`/`input_index` when `output_name`/`input_name` is
  given. The named selector takes precedence instead of being overridden by
  index 0 in the plugin; without a name the default index behavior is unchanged.
- `gh_build_graph` `values` entries now expose their structured shape to MCP
  clients: `target` and `value` are required, optional `input_name`,
  `input_index`, `min`, `max` and `decimals` carry descriptions and bounds,
  and unexpected nested keys are refused by tool validation before reaching
  the plugin. When `input_name` is given, the wrapper omits `input_index` so
  the named port wins. The contract and docstring document value targets,
  including that writing a component input replaces its existing sources.
- Works with mcp SDK 2.0.0 through 2.4.0. On 2.0.0 the server failed at import
  because the SDK tried to derive an output schema for `capture_viewport`. From
  SDK 2.4.0 on, tools that return an object send it directly as
  `structuredContent` instead of under a `result` key, and their `outputSchema`
  says so. Text content holds the same JSON, now without indentation. SDK 2.4.0
  needs Python 3.11; on Python 3.10 the newest usable SDK is 2.3.0.

### Plugin (`rhinomcp` on Yak)

- `save_document_copy` validates the path (absolute, ends in `.3dm`, folder
  exists, not a folder itself, a leading `~` is refused), writes the copy to a
  staging file beside the destination, reads it back with `File3dm.Read`, and
  only then moves it into place. A failed write or read-back leaves an
  existing destination unchanged, and the staging file is always removed.
- The document keeps its path, name, modified flag and selection, and the
  save opens no undo record. The command is marked `ReadOnly`, so
  `describe_capabilities` lists it as `read_only` and it is not kept as a last
  change result.
- `counts_by_type` uses the type names `get_context` and `get_objects` report.
  Instance definition geometry is not counted. Hidden objects are in the file
  and are counted, so `object_count` can exceed the one `get_context` reports.
- Refusals carry a code and one sentence of guidance: `invalid_argument` for
  a bad path or an existing file without `overwrite`, `not_found` for a
  missing folder, `rhino_error` for a denied or locked write and for a failed
  read-back.
- `mcptest` covers the save: refusal without `overwrite` keeps the first
  file's bytes, `overwrite` replaces it, bad paths are refused, no staging
  file is left, and the document's path, name, modified flag and selection are
  unchanged.
- `extrude_profile`, `array_linear` and `contour_curves` (#110) validate every
  input and compute all new geometry before the first object is added. If an
  add fails midway, the objects the call already added are deleted and the
  call fails, so a failed call leaves nothing behind. Each call is one undo
  step. Errors name the source object and, where it applies, the step or plane
  index.
- `extrude_profile` shares its loop checks with `create_planar_region` through
  one helper (`BuildPlanarProfile`); `create_planar_region` keeps its messages
  and result. A direction lying in the profile plane is refused by an explicit
  check against the plane normal at the document angle tolerance, because
  RhinoCommon returns a flat Brep that still reports valid and solid for it.
  The solid is flipped when RhinoCommon returns it facing inward, and `volume`
  is positive. The solid goes on the current layer.
- `array_linear` copies keep their source's layer, name, colour, material and
  user strings. Group membership follows Rhino's Copy and Array commands: the
  copies made at one step form new groups of their own, one per source group,
  and the source's group is not enlarged.
- `contour_curves` joins the fragments of each source and plane at the model
  tolerance before counting them, so a plane lying on a face gives one closed
  loop instead of open pieces. Each curve goes on its source's layer. Points
  where a plane only touches an object are not reported.
- `mcptest` covers the three: a two-hole profile on a flat and a tilted plane
  becomes one outward-facing closed solid of the expected volume; zero and
  in-plane directions, touching or noncoplanar holes and open curves are
  refused; two grouped objects at seven stations give twelve copies at exact
  offsets with layer, name, colour and user strings kept; a box gives closed
  contours (also where the plane lies on its top face), an open surface gives
  open ones, and a plane outside gives none; every refusal leaves the object
  count unchanged.

### Contracts

- `commands/save_document_copy.json`, `responses/save_document_copy_result.json`,
  and `save_document_copy` in the `protocol.json` command enum.
- `commands/extrude_profile.json`, `commands/array_linear.json` and
  `commands/contour_curves.json`, each with `additionalProperties: false`, the
  matching `responses/*_result.json`, and the three names in the
  `protocol.json` command enum.

## 0.5.2 — unreleased (prepared 2026-11-12)

Undo groups: one Undo can take back a whole multi-step change instead of one
tool call at a time. 0.5.0 deferred per-turn undo grouping because stdio MCP
has no turn boundary; here the client that knows the boundary marks it, either
a host around each agent turn or an agent around one multi-step edit.
Everything is additive; against a plugin older than 0.5.2 the server refuses
the new commands with update advice.

### Server (`rhinomcp` on PyPI)

- New `begin_undo_group` and `end_undo_group` tools. Between the two, every
  change to the document is one undo step, listed by Rhino as `MCP: <name>`.
  `end_undo_group` with no group open returns `ended: false` instead of
  failing, with `last_group` saying why the previous group already ended.
  Both are annotated not read-only and not destructive. Require plugin 0.5.2.
  `end_undo_group(force=True)` ends a group another client began, for one
  whose client is gone.
- Every command envelope carries a `session` token, one per server process,
  so the plugin knows the client across reconnects: a timeout or dropped
  socket no longer ends the client's undo group. Older plugins ignore it.
- `_undo_group`, attached by the plugin to the first change after the
  client's group ended without `end_undo_group`, is stripped before response
  validation like `_delta` and `_health`.
- New `get_last_change_result` tool (#103): the result of the most recent
  change this client made, whether or not it received it. After a change
  reports a timeout, the agent asks for the result instead of repeating the
  change. It answers `found: false` when nothing is kept. Read-only; waits at
  least 60 seconds, because a call made while the change is still running
  waits for it. Requires plugin 0.5.2.
- The `timeout` error for a change names `get_last_change_result` as the next
  step when the connected plugin has it; against an older plugin it keeps the
  "inspect the document or canvas" wording.
- Version tables: `begin_undo_group`, `end_undo_group` and
  `get_last_change_result` in `COMMANDS_SINCE`.

- Panel entries take `size` (`[width, height]` in canvas units), `draw_paths`
  and `draw_indices` in `gh_add_component`, `gh_update_component`,
  `gh_build_graph` and `gh_mutate_graph` (create and update). Before, a Panel
  always had Grasshopper's default 160 x 100 and no tool could change it (#98).
  Against a plugin older than 0.5.2 the server refuses the three fields with
  update advice instead of letting them be dropped; the check now reaches
  parameters that sit on the entries of a list.

### Plugin (`rhinomcp` on Yak)

- `begin_undo_group` (`name`, optional `idle_timeout_seconds`, default 120,
  at most 3600) opens one undo record on the active document;
  `end_undo_group` ends it. While it is open, each command's own record is
  declined by Rhino and its changes land in the group's record.
- A group belongs to the client that began it: to its envelope `session`
  token if it sent one, otherwise to its connection.
- A group never outlives its use: the plugin ends it when no command from its
  own client arrives for the idle timeout (other clients' commands do not
  keep it alive), when a client without a session token disconnects, and when
  its document is closed or another document becomes active. A message in the
  Rhino command line says why, and the owner's next mutating command carries
  an `_undo_group` block with the group's name and `end_reason`.
- `end_undo_group` with `force: true` ends another client's group
  (`end_reason: "forced"`); without it that is refused.
- A second `begin_undo_group` while a group is open, and `end_undo_group`
  from a client other than the one that began the group, are refused with
  `invalid_argument`. A record Rhino declines (a command is still running, or
  undo is off) is refused with `rhino_error`.
- The plugin keeps each session's last change result: what the most recent
  command not marked read-only was answered with, a failed one included, kept
  whether or not the reply was delivered. It is replaced only by that
  session's next change, has no time limit, outlives its document, and is
  dropped on `mcpstop`. Results are kept for the 16 sessions that changed
  something most recently, and only for clients that send a session token.
  `get_last_change_result` returns it with the command name, status, seconds
  since it finished and the document name. A `dry_run` is not kept.
- New `ManagesUndo` flag on `[McpCommand]` for commands that handle undo
  records themselves (`undo`, `redo`, `begin_undo_group`, `end_undo_group`):
  the dispatcher gives them no record of its own, and unlike `ReadOnly` they
  are still listed as mutating.
- The dispatcher ends a command's undo record only when Rhino opened one,
  instead of passing a declined record's serial 0 to `EndUndoRecord`. On
  Rhino 8.37 for macOS `EndUndoRecord(0)` returns false and leaves the open
  record alone, so this states the documented contract rather than changing
  behaviour.

- `execute_rhinocommon_csharp_code` scripts can name Grasshopper types by
  their full name (`Grasshopper.Instances.ActiveCanvas`,
  `Grasshopper.Kernel.Special.GH_Panel`), so reaching the canvas from a script
  no longer needs reflection. No Grasshopper namespace is imported by default,
  and a script that only uses RhinoCommon runs as before (#107).
- A Panel's `size`, `draw_paths` and `draw_indices` can be set when it is
  created and changed afterwards; resizing keeps its position. On any object
  that is not a Panel the fields are refused, naming the field and the object.
  `gh_get_component_info`, `gh_get_canvas_state`, `gh_get_graph` and the
  add / update results report all three, with the size Grasshopper applied
  (it enforces its own minimum). A rolled-back `gh_mutate_graph` restores them.
- Auto-layout (`gh_layout_components` and `layout` in the two graph commands)
  no longer overlaps objects that are larger than a grid cell: such an object
  pushes the ones after it right or down. `x_spacing` and `y_spacing` are
  unchanged as the grid pitch, so a graph whose objects fit keeps the same
  positions. Two default Panels in one column used to overlap by 10 (#98).

### Fixed

- `undo` and `redo` no longer leave an undo record open. Called outside a
  command, as the bridge calls them, `RhinoDoc.Undo` and `RhinoDoc.Redo` leave
  the record Rhino opens for the step recording (seen with 0.5.1 on Rhino 8.37
  for macOS). `undo` with `steps` above 1 then stopped after one step, every
  later change landed in that record, the next `undo` answered "Nothing to
  undo", and Rhino declined every new record, an undo group's included. Both
  commands now end that record after each step.
- `gh_build_graph` no longer accepts input it then ignores (#94):
  - `value` on a floating parameter (Integer, Number, Text, Boolean, Point,
    Vector, Plane) sets its data, and on a Value List selects the item. It was
    applied to sliders, toggles and panels only, so an Integer stayed empty.
    `value` on a component with inputs is refused with advice to use `values`.
    The same holds for `gh_add_component` and `gh_mutate_graph` create
    operations. `value_count` now counts component values as well as `values`
    entries.
  - A group with a key the plugin does not know, such as `members` for
    `targets`, is refused. It used to fall back to grouping every object in
    the request. `gh_mutate_graph` groups behave the same.
  - Group `color` takes `[r, g, b]` or `[r, g, b, a]`. A fourth value was
    dropped and alpha forced to 255. Each created group reports its `color`.
- The Windows tray app no longer locks the open `.3dm` (#81). `mcpstart`
  started `RhinoMCPTray.exe` in a way that handed it a copy of every
  inheritable handle Rhino held, and the tray outlives the Rhino that started
  it, so saves failed and the document went read-only. It now starts without
  inheriting handles.
- `gh_get_canvas_state` and the other Grasshopper readers no longer freeze
  Rhino on a parameter whose data type is abstract, such as the generic input
  on the placeholder Grasshopper puts in for a missing plugin's component.
  Reading its `TypeName` opened a modal "Grasshopper breakpoint" dialog that
  blocked every MCP command (#93); such a parameter now reports its data
  type's name.
- `create_objects` keeps every item when several share a name. The server
  keyed the batch by name, so seven "Porch post" items made one object while
  the reply counted one success (#84). Items are now keyed by position;
  errors name the item and its position.
- `execute_rhinoscript_python_code` returns `print()` output once. Prints
  also reach Rhino's command window, so they came back twice (#83).
- `delete_layer` reports a delete Rhino refuses instead of "deleted": the
  current layer, or one that still holds objects or sublayers, is refused
  with `invalid_argument` and says what to do first (#86).
- `delete_object(all=true)` deletes object by object inside the command's
  undo record instead of clearing the object table, so one Undo restores the
  model (#89). Locked objects stay and are counted in `skipped_count`.
- `get_document_summary` no longer merges nested layers that share a short
  name, where the smallest count overwrote the rest (#91). The new
  `objects_by_layer_path` is keyed by full path, and `objects_by_layer` sums
  same-named layers.
- Grasshopper search results carry `obsolete` and `hidden` flags, and current
  components rank ahead of superseded ones with the same name, also when
  `gh_build_graph` resolves a `component_name` (#90).
- The plugin's bridge no longer wedges or grows without bound on a client
  that sends bare JSON (servers before framing). A complete but invalid
  object gets an error and later commands on that connection still run; a
  message over 64 MB, or bytes that can't start a JSON object, get an error
  and the connection is closed. Every command is parsed with an explicit
  nesting limit of 64 (#97).
- The script tools' descriptions no longer claim that a failed script's
  changes are undone. Document changes are one undo step; files, network
  calls and processes a script starts are not reversible (#97).
- A command that outlives the server's timeout is no longer reported as a
  plain failure (#88). The plugin finishes a command whether or not the
  server is still waiting, so an agent that retried a timed-out
  `create_objects` created everything twice.
  - The `timeout` error for a command that changes the document or canvas now
    says the outcome is unknown, that the command has probably completed, and
    that repeating it blindly can apply the change twice. For a read-only
    command it says repeating is safe.
  - `create_objects`, `modify_objects`, `gh_build_graph`, `gh_mutate_graph`,
    `gh_run_solution`, `gh_expire_solution` and `gh_set_parameter_value` wait
    at least 60 seconds for the plugin. `RHINO_MCP_TIMEOUT` (default 15) still
    applies to every command and raises this limit too when set higher.
  - Plugin: `create_objects` and `modify_objects` redraw the viewports once
    per call instead of once or twice per item.
  - The `create_objects` description says that `BOX` is centered on its
    translation, as `create_object` already did.

### Documentation

- The README states the requirements: Rhino 8.20 or later, running on
  .NET 8. It adds a troubleshooting entry for `mcpstart` being an unknown
  command (#27, #44) and says how to load a plugin you built yourself, and
  that `yak push` is for the package owner only (#14).
- New `SECURITY.md`: how to report a vulnerability privately, which versions
  get fixes, and the threat model (#97, from the audit in #48).

### Behaviour changes

- Inside an open undo group, `undo` and `redo` are refused with
  `invalid_argument`: the newest record is the group's own, still being
  recorded, so neither could revert a single step.
- `describe_capabilities` lists `undo` and `redo` with `read_only: false`;
  they change the document, and were listed as read-only only because the
  flag also meant "no undo record".

## 0.5.1 — unreleased (prepared 2026-11-07)

A patch found by harness milestone M7 (25 runs on 0.5.0, see
`experiments/workflow/M7.md`): four of the seven flagged runs were agents
listing a layer they were about to create.

### Plugin

- `get_objects` with a `layer_filter` naming a layer that does not exist
  returns an empty listing again, as it did before 0.5.0, instead of refusing
  with `not_found`. `select_objects` keeps refusing an unknown `layer`, since
  selecting on a missing layer is a mistake rather than a look-ahead.

## 0.5.0 — unreleased (prepared 2026-11-07)

A perception release: agents can ground themselves before the first edit, see
what a viewport capture shows, point the camera, filter selections and listings
more precisely, and get errors that say what to try next. Everything is
additive; against a plugin older than 0.5.0 the server refuses the new commands
and parameters with update advice instead of letting them be ignored.

### Server (`rhinomcp` on PyPI)

- Coded errors with guidance. A failure now reads `code: message`, with one
  sentence of guidance on the next line. Codes come from a closed set:
  `invalid_argument`, `not_found`, `unsupported`, `rhino_error`, `timeout`,
  `internal`. Socket timeouts raise `timeout`; plugin-too-old refusals from the
  version tables raise `unsupported` with the update advice as guidance. Errors
  without a code stay valid and read as the bare message.
- Tool wrappers that used to return error text as a successful result
  (`create_layer`, `create_objects`, `delete_layer`, `get_commands`,
  `get_document_summary`, `get_objects`, `get_or_set_current_layer`,
  `get_selected_objects_info`, `modify_objects`, `run_command`,
  `select_objects`, `undo`, `redo`) now raise a real tool error.
- Complete tool annotations: every tool, the Grasshopper family included, has a
  title, a read-only hint and a destructive hint. A registry test fails when a
  new tool ships without them.
- New `get_context` tool: one bounded, read-only snapshot of the document
  (name, path, units, absolute and angle tolerance), the current layer and layer
  count, object count with the top eight types, selection count with the first
  twenty ids, the active viewport's name, projection, display mode and camera,
  the scene bounding box, and the number of open Grasshopper definitions.
  `get_document_summary` is unchanged. Requires plugin 0.5.0.
- `capture_viewport` returns the image followed by a text block of metadata:
  viewport name, display mode, projection, image size, camera location, target
  and up, lens length, scene bounding box, visible and total object counts.
  **The result is now an image plus text instead of a bare image.** New
  parameters: `display_mode`, `camera_location`, `camera_target`,
  `lens_length`, `frame_object_ids`, `frame_bbox` and `format` (`png`, the
  default, or `jpeg`). Size defaults are unchanged. Requires plugin 0.5.0.
- New `set_camera` tool (location, target, up, lens length, perspective or
  parallel projection) and `zoom_to` tool (all objects, the selection, object
  ids or a layer). Both change the view, create no undo record and are
  annotated not read-only. Require plugin 0.5.0.
- `select_objects` filters gain `ids`, `layer`, `type`, `hidden` and `locked`,
  combined with the existing name, color and custom-attribute filters under the
  same and/or rule. The result says how many matched objects Rhino could not
  select because they are hidden or locked. Requires plugin 0.5.0.
- `get_objects` gains `ids`, `selected_only`, `include_hidden` and
  `include_locked`. `include_locked` defaults to true and `include_hidden` to
  false, so a call without them lists what it listed before. Requires plugin
  0.5.0.
- Server instructions and the `overview` and `verification` guides tell agents
  to call `get_context` before the first edit, read capture metadata before
  trusting a picture, and act on error guidance instead of retrying.
  `guidance_version` is now 3.
- Version tables: `get_context`, `set_camera` and `zoom_to` in
  `COMMANDS_SINCE`; the seven `capture_viewport`, five `select_objects` filter
  and four `get_objects` parameters in `PARAMS_SINCE`.

### Plugin (`rhinomcp` on Yak)

- Error replies carry `code` and `guidance`. Unknown objects and layers return
  `not_found`; malformed GUIDs and out-of-range material index, pipe radius and
  curve degree return `invalid_argument`.
- `get_context`, `set_camera` and `zoom_to` commands. `get_context` only
  reads; `set_camera` and `zoom_to` change the view, create no undo record and
  are annotated not read-only.
- `capture_viewport` applies display mode, camera, lens and framing only for
  the capture and restores the viewport afterwards. An explicit camera
  (`camera_location`, `camera_target` or `lens_length`) combined with framing
  (`frame_object_ids`, `frame_bbox` or `zoom_to_fit`), or an unknown display
  mode, is refused with `invalid_argument`; unknown frame ids with
  `not_found`. A degenerate framing box is padded as `zoom_to` pads it. JPEG
  output.
- `select_objects` and `get_objects` honour the new filters; an unknown id or
  layer in a filter is refused with `not_found`.
- Several Rhino instances can run a bridge at the same time. `mcpstart` takes
  the first free port from 1999 to 2008; `-mcpstart Port=<n>` or the
  `RHINO_MCP_PORT` environment variable pin one. A taken port is reported and
  nothing starts, instead of an exception. The port is printed and, on
  Windows, prefixed to the Rhino window title.
- `mcpstatus` command: port, how it was chosen, document, connected clients
  and their latest command.
- Windows tray icon (`RhinoMCPTray.exe`, shipped next to the plug-in and
  started by `mcpstart`): one window listing every Rhino running a server,
  with port, matching MCP entry, Rhino/Grasshopper documents and connected
  clients, named after the client process (e.g. the Claude Code session and
  its working folder). `mcpwindow` opens it; clicking an instance brings that
  Rhino to the front.
- `mcpstop` closes open client connections immediately.

### Behaviour changes

- A plugin error no longer closes the socket; the next command reuses the
  connection.
- `get_or_set_current_layer` returns `not_found` for an unknown layer instead of
  silently falling back to the current layer.
- `delete_layer` returns `not_found` for an unknown layer instead of a
  `success: false` result.
- An unknown `layer_filter` in `get_objects` returns `not_found` instead of an
  empty listing.

### Claude Code plugin

- The repository is a Claude Code plugin marketplace. The `rhinomcp` plugin
  adds `rhino-modeler`, `rhino-inspector` and `grasshopper-builder` agents, a
  `/scene` command that calls `get_context` and a `/snapshot [display mode]`
  command that captures the viewport. Install with
  `claude plugin marketplace add jingcheng-chen/rhinomcp` and
  `claude plugin install rhinomcp@rhinomcp`; the MCP server is configured
  separately as `rhino`.

### Deferred

- Document open/save/close, multi-instance targeting from the server,
  `set_layer_material`, per-turn undo grouping, Rhino 9 / Grasshopper 2,
  coercion notes on success responses, coding the remaining error sites, the
  30-item caps in `get_document_summary`, and the in-Rhino chat panel,
  `ask_user` tool and Claude Desktop connector bundle.

## 0.4.1.1 — unreleased (prepared 2026-09-13)

### Fixed

- Normalize numeric negative zero in plugin results before response validation
  and MCP output. Strict clients can now consume geometry containing `-0.0`
  without rejecting an already-completed operation (#57). Nonzero measurements
  and strings are preserved. The fix works with existing plugins; raw TCP
  responses are unchanged.
- Version compatibility checks retain nonzero fourth components, distinguishing
  patch revision `0.4.1.1` from `0.4.1`.

## 0.4.1 — unreleased (prepared 2026-09-10)

### Fixed

- `get_object_info` guidance now names the accepted `id` and `name` selectors,
  states that at least one is needed, and explains ID precedence and discovery.
  The signature, response and execution behavior are unchanged.
- `update_object_attributes` works again with the Newtonsoft assembly loaded by
  Rhino 8. A missing overload prevented all updates in 0.4.0, including calls that
  only changed an object's layer. This was a 0.4.0 regression; see Changed below.
- Attribute edits use a detached copy before committing, preserving existing and
  newly assigned user strings. Scalar encoding, null deletion and validation stay
  unchanged; no wire-contract change is required.

### Changed

- Newtonsoft.Json is pinned to 13.0.3, the version Rhino 8 bundles and loads
  before any plugin. 0.4.0 compiled against 13.0.4, whose new
  `JToken.ToString(Formatting)` overload the compiler chose for an unchanged call;
  Rhino's 13.0.3 has no such overload, so every attribute update failed at runtime.
  Compiling against the bundled version keeps that class of mismatch impossible.

## 0.4.0 — unreleased (prepared 2026-09-09)

### Fixed: fresh installs of 0.3.2 fail to start

`rhinomcp 0.3.2` on PyPI declares `mcp[cli]>=1.16.0` with no upper bound. Since
MCP Python SDK 2.0 (2026-07-28) removed `mcp.server.fastmcp`, a new `uvx rhinomcp`
install resolves the 2.x SDK and fails at import. 0.4.0 moves the server to the
2.x API (`mcp>=2.0.0,<3`) instead of pinning the retired 1.x line.

### Server (`rhinomcp` on PyPI)

- MCP Python SDK 2.x. The tool catalog, prompts, resources and instructions are
  unchanged for clients; no client configuration changes are needed.
- Tool errors keep their text. SDK 2.x reports an unexpected tool exception to
  the client as only `Error executing tool <name>`; RhinoMCP re-raises failures
  as `ToolError` so messages such as "start Rhino and run `mcpstart`" still reach
  the agent.
- Version compatibility guard. The server reads the plugin's version once per
  connection and warns when the two differ; `describe_capabilities` now also
  reports `server_version`, `plugin_matches_server` and `update_advice`. A
  command the connected plugin does not support fails with update instructions
  instead of a bare "Unknown command type", and a parameter an older plugin would
  silently ignore (`sweep1.cap_planar_ends`) is refused rather than dropped.
- Client configuration in the README now launches `uvx rhinomcp@latest`, so the
  server is re-resolved on every client start instead of staying on the first
  version uv downloaded. See "Staying up to date" in the README.
- New `create_planar_region` tool: builds a planar face from closed boundary
  curves, with inner boundaries as holes. Requires plugin 0.4.0.
- New `get_modeling_guidance` tool, the `rhinomcp://guidance/{topic}` resource and
  six packaged guides (`overview`, `transforms`, `planar_regions`, `organization`,
  `verification`, `recovery`). The `asset_general_strategy` prompt and the server
  instructions use the same packaged content. No experiment checkout or separate
  skill is required.
- `sweep1` gains `cap_planar_ends` (default off). Requires plugin 0.4.0; an older
  plugin ignores the flag and returns uncapped surfaces.
- `create_layer`: `parent` accepts an exact full path such as `Assembly::Left`;
  a simple name must identify exactly one layer. Missing or ambiguous parents
  return errors instead of creating a mislocated layer (plugin 0.4.0).
- `capture_viewport`: `zoom_to_fit` fits visible objects to the requested image
  size, and the original camera and projection are restored afterwards
  (plugin 0.4.0).
- `analyze_objects`: `naked_edge_count` counts all naked topological edges,
  including inner hole boundaries (plugin 0.4.0; 0.3.2 reports outer edges only).
- `create_object` documents anchor points (centered boxes, base-anchored
  cylinders); `modify_object` documents its pivot and transform order.
- Development: dependencies refreshed to current releases; the lint rule set is
  pinned in the root `ruff.toml` because ruff 0.16 widened its defaults.

### Plugin (`rhinomcp` on Yak)

- `create_planar_region` command with coplanarity and planar-face checks.
- `sweep1`: optional planar-end capping at document tolerance. Every result must
  become a valid solid before any is added; otherwise the command fails without
  changing the document.
- `create_layer`: parent lookup by full path or unique name, with explicit
  not-found and ambiguous-name errors.
- `capture_viewport`: snapshots every viewport before refreshing or fitting and
  restores camera, target and projection without another redraw; finishes queued
  redraws on Mac before capturing.
- `analyze_objects`: Brep naked edges are counted from edge valence, so inner
  loops are included and seams are not.
- Newtonsoft.Json 13.0.4 (reverted in 0.4.1: Rhino 8 loads its own 13.0.3).

### Experiments harness (contributors)

- Gateways moved to SDK 2.x; the native pilot registers low-level handlers and
  returns gateway rejections as tool errors as before. Recorded catalogs keep the
  camelCase wire format. Comparisons against runs recorded before this change
  must use their archived sources.

## 0.3.2 and earlier

See the GitHub releases for earlier versions.
