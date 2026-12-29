"""
Mock Rhino Server for testing.

This provides a fake Rhino server that responds to MCP commands,
allowing integration testing without running actual Rhino.

Usage:
    python -m tests.mock_rhino_server

Or in tests:
    from tests.mock_rhino_server import MockRhinoServer
    server = MockRhinoServer()
    server.start()
    # ... run tests ...
    server.stop()
"""

import json
import os
import socket
import threading
import time
import uuid
from typing import Dict, Any, Optional


class MockRhinoError(Exception):
    """A handler failure answered with a code and guidance, like the plugin's
    McpException. Plain exceptions stay uncoded, like every other plugin error."""

    def __init__(self, code: str, message: str, guidance: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.guidance = guidance



def _json_depth(value) -> int:
    """Container nesting depth, counted like Newtonsoft's MaxDepth: a flat
    object is 1."""
    if isinstance(value, dict):
        return 1 + max((_json_depth(v) for v in value.values()), default=0)
    if isinstance(value, list):
        return 1 + max((_json_depth(v) for v in value), default=0)
    return 0


class _LegacyMessageScanner:
    """Mirrors LegacyMessageScanner in RhinoMCPServer.cs: finds where each bare
    JSON object ends by balancing braces and brackets outside strings,
    resuming where the last scan stopped."""

    def __init__(self, max_size: int):
        self.max_size = max_size
        self._reset()

    def _reset(self):
        self.position = 0
        self.depth = 0
        self.started = False
        self.in_string = False
        self.escaped = False

    def _consume(self, pending: bytearray, count: int):
        del pending[:count]
        self._reset()

    def scan(self, pending: bytearray):
        """Return ("complete", bytes), ("incomplete", None) or ("fatal", message)."""
        while self.position < len(pending):
            b = pending[self.position]
            if not self.started:
                if b in b" \t\r\n":
                    self.position += 1
                    continue
                if b != ord("{"):
                    self._consume(pending, len(pending))
                    return "fatal", (
                        "Invalid message: each command must be a JSON object "
                        "starting with '{'"
                    )
                self.started = True
                self.depth = 1
            elif self.in_string:
                if self.escaped:
                    self.escaped = False
                elif b == ord("\\"):
                    self.escaped = True
                elif b == ord('"'):
                    self.in_string = False
            elif b == ord('"'):
                self.in_string = True
            elif b in b"{[":
                self.depth += 1
            elif b in b"}]":
                self.depth -= 1
                if self.depth == 0:
                    length = self.position + 1
                    payload = bytes(pending[:length])
                    self._consume(pending, length)
                    return "complete", payload
            self.position += 1
        if len(pending) > self.max_size:
            self._consume(pending, len(pending))
            return "fatal", (
                f"Message exceeds {self.max_size} bytes without a complete "
                "JSON object"
            )
        return "incomplete", None


class MockRhinoServer:
    """A mock Rhino server for testing MCP commands."""

    # Same sentences the plugin attaches (plugin/McpException.cs).
    OBJECT_NOT_FOUND_GUIDANCE = (
        "Call get_objects or get_selected_objects_info to find a valid object "
        "id or name."
    )
    LAYER_NOT_FOUND_GUIDANCE = (
        "Call get_document_summary to list existing layers, or create_layer to "
        "make it first."
    )

    def __init__(self, host: str = "127.0.0.1", port: int = 1999,
                 legacy_plugin: bool = False, plugin_version: str = "0.5.0"):
        self.host = host
        self.port = port
        self.server_socket: Optional[socket.socket] = None
        self.running = False
        self.thread: Optional[threading.Thread] = None
        # Stand in for a plugin built before dry_run existed: it never advertises
        # supports_dry_run, and it drops the flag it doesn't know about instead of
        # previewing, so the boolean handlers mutate the document for real.
        self.legacy_plugin = legacy_plugin
        # The version describe_capabilities reports. Commands added after it
        # (COMMANDS_ADDED) are left out of the handler table, the way an older
        # plugin simply does not have them.
        self.plugin_version = plugin_version
        self._handler_table: Optional[Dict[str, Any]] = None
        # Command types received, in order, so a test can assert what was sent.
        self.received_commands: list = []
        # The params each command type last arrived with, for pass-through tests.
        self.received_params: Dict[str, Dict[str, Any]] = {}
        # Seconds to wait before answering, so a test can provoke a client timeout.
        self.response_delay = 0.0
        # Each session's last change result, oldest first.
        self.last_changes: Dict[str, Dict[str, Any]] = {}
        self.document_name = "mock.3dm"
        # Makes save_document_copy fail at its read-back step.
        self.fail_save_read_back = False

        # Mock document state
        self.objects: Dict[str, Dict[str, Any]] = {}
        # Shaped like the plugin's SerializeLayer output (layer_info.json):
        # color is an {r,g,b} object, parent is a guid.
        self.layers: Dict[str, Dict[str, Any]] = {
            "Default": {
                "id": str(uuid.uuid4()),
                "name": "Default",
                "color": {"r": 0, "g": 0, "b": 0},
                "parent": "00000000-0000-0000-0000-000000000000",
            }
        }
        self.current_layer = "Default"
        # Ids in selection order, replaced by each select_objects like the
        # plugin's UnselectAll + Select.
        self.selected_ids: list = []
        # View state, which set_camera and zoom_to change. Like the plugin's
        # views, it is not part of the document and never enters the undo stack.
        self.viewports: Dict[str, Dict[str, Any]] = {
            "Perspective": self._viewport("perspective", [100.0, -100.0, 100.0], [0.0, 0.0, 1.0]),
            "Top": self._viewport("parallel", [0.0, 0.0, 100.0], [0.0, 1.0, 0.0]),
            "Front": self._viewport("parallel", [0.0, -100.0, 0.0], [0.0, 0.0, 1.0]),
            "Right": self._viewport("parallel", [100.0, 0.0, 0.0], [0.0, 0.0, 1.0]),
        }
        self.active_viewport = "Perspective"
        self.undo_stack: list = []
        self.redo_stack: list = []
        # The open undo group, like the plugin's: one undo record collecting
        # every change until end_undo_group, owned by the connection that began
        # it. Its actions become one undo_stack entry when it ends.
        self.undo_group: Optional[Dict[str, Any]] = None
        # The previous group, when it ended without end_undo_group.
        self.undo_group_ended_unasked: Optional[Dict[str, Any]] = None
        # The socket whose command is being processed, per handler thread.
        self._client = threading.local()

    def start(self):
        """Start the mock server in a background thread."""
        self.running = True
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        self.server_socket.settimeout(1.0)

        self.thread = threading.Thread(target=self._run)
        self.thread.daemon = True
        self.thread.start()
        print(f"Mock Rhino server started on {self.host}:{self.port}")

    def stop(self):
        """Stop the mock server."""
        self.running = False
        if self.server_socket:
            self.server_socket.close()
        if self.thread:
            self.thread.join(timeout=2.0)
        print("Mock Rhino server stopped")

    def _run(self):
        """Server main loop."""
        while self.running:
            try:
                client_socket, addr = self.server_socket.accept()
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_socket,)
                )
                client_thread.daemon = True
                client_thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"Server error: {e}")

    # Mirrors the plugin's wire protocol (RhinoMCPServer.cs): messages are a
    # 4-byte big-endian length header plus UTF-8 JSON in both directions;
    # legacy clients that open with bare JSON ('{' or whitespace) get the old
    # unframed behavior for the whole connection.
    FRAME_HEADER_SIZE = 4
    MAX_FRAME_SIZE = 64 * 1024 * 1024
    MAX_JSON_DEPTH = 64
    _LEGACY_FIRST_BYTES = b"{ \t\r\n"

    def _handle_client(self, client_socket: socket.socket):
        """Handle a client connection, sniffing framed vs legacy protocol."""
        pending = bytearray()
        scanner = _LegacyMessageScanner(self.MAX_FRAME_SIZE)
        framed: Optional[bool] = None
        try:
            while self.running:
                data = client_socket.recv(65536)
                if not data:
                    break
                pending.extend(data)

                if framed is None:
                    framed = pending[0:1] not in [
                        bytes([b]) for b in self._LEGACY_FIRST_BYTES
                    ]

                if framed:
                    # Drain every complete frame so pipelined commands all
                    # execute, in order — same as the plugin.
                    while len(pending) >= self.FRAME_HEADER_SIZE:
                        frame_length = int.from_bytes(
                            pending[: self.FRAME_HEADER_SIZE], "big"
                        )
                        if frame_length <= 0 or frame_length > self.MAX_FRAME_SIZE:
                            raise ValueError(
                                f"Invalid frame length {frame_length}"
                            )
                        if len(pending) < self.FRAME_HEADER_SIZE + frame_length:
                            break
                        payload = bytes(
                            pending[
                                self.FRAME_HEADER_SIZE : self.FRAME_HEADER_SIZE
                                + frame_length
                            ]
                        )
                        del pending[: self.FRAME_HEADER_SIZE + frame_length]
                        self._respond(client_socket, payload, framed=True)
                else:
                    # Legacy: bare JSON objects. The scanner finds where each
                    # one ends; a complete-but-invalid object gets an error and
                    # the connection goes on, a lost boundary drops it.
                    while True:
                        state, payload = scanner.scan(pending)
                        if state == "complete":
                            self._respond(client_socket, payload, framed=False)
                            continue
                        break
                    if state == "fatal":
                        self._send_error(client_socket, payload, framed=False)
                        break
        except Exception as e:
            print(f"Client handler error: {e}")
        finally:
            # Like the plugin, a group a connection owns must not outlive it. A
            # group owned by a session token survives: its client reconnects.
            if self.undo_group and self.undo_group["owner"] == ("socket", client_socket):
                self._close_undo_group("client_disconnected")
            client_socket.close()

    def _respond(self, client_socket: socket.socket, payload: bytes, framed: bool):
        """Process one command payload and write the response in the
        connection's protocol."""
        try:
            command = json.loads(payload.decode("utf-8"))
            self._client.socket = client_socket
            session = command.get("session")
            self._client.session = session if isinstance(session, str) and session else None
            if not isinstance(command, dict):
                raise ValueError("a command must be a JSON object")
            if _json_depth(command) > self.MAX_JSON_DEPTH:
                raise ValueError(
                    f"nesting exceeds the maximum depth of {self.MAX_JSON_DEPTH}"
                )
            response = self._process_command(command)
            if self.response_delay:
                time.sleep(self.response_delay)
        except (json.JSONDecodeError, UnicodeDecodeError, ValueError) as e:
            response = {"status": "error", "message": f"Invalid JSON: {e}"}
        self._write(client_socket, response, framed)

    def _send_error(self, client_socket: socket.socket, message: str, framed: bool):
        self._write(client_socket, {"status": "error", "message": message}, framed)

    def _write(self, client_socket: socket.socket, response: dict, framed: bool):
        body = json.dumps(response).encode("utf-8")
        if framed:
            client_socket.sendall(
                len(body).to_bytes(self.FRAME_HEADER_SIZE, "big") + body
            )
        else:
            client_socket.sendall(body)

    # Commands the plugin treats as mutating (non-ReadOnly). Only these get a
    # _delta attached when include_delta is set, mirroring the plugin's
    # ExecuteCommandInternal (read-only commands never carry a delta).
    _MUTATING_COMMANDS = {
        "create_object", "create_objects", "modify_object", "modify_objects",
        "delete_object", "boolean_union", "boolean_difference",
        "boolean_intersection", "loft", "extrude_curve", "sweep1",
        "offset_curve", "pipe", "run_command",
        "extrude_profile", "array_linear", "contour_curves",
        "execute_rhinoscript_python_code", "execute_rhinocommon_csharp_code",
        "undo", "redo", "create_layer", "delete_layer",
        "begin_undo_group", "end_undo_group",
    }

    # Mutating commands that handle undo records themselves, mirroring the
    # plugin's [McpCommand(..., ManagesUndo = true)]: no undo-group count, no
    # _undo_group notice.
    _MANAGES_UNDO = {"undo", "redo", "begin_undo_group", "end_undo_group"}

    # Commands whose handler honors a params-level dry_run preview, mirroring the
    # plugin's [McpCommand(..., SupportsDryRun = true)]. dry_run on anything else
    # is rejected; a dry_run on one of these previews and carries no delta/health.
    SUPPORTS_DRY_RUN = {
        "boolean_union", "boolean_difference", "boolean_intersection",
    }

    # Commands newer than the oldest plugin a test may impersonate, with the
    # plugin version that introduced them.
    COMMANDS_ADDED = {
        "get_context": (0, 5, 0),
        "set_camera": (0, 5, 0),
        "zoom_to": (0, 5, 0),
        "begin_undo_group": (0, 5, 2),
        "end_undo_group": (0, 5, 2),
        "get_last_change_result": (0, 5, 2),
        "save_document_copy": (0, 5, 3),
        "extrude_profile": (0, 5, 3),
        "array_linear": (0, 5, 3),
        "contour_curves": (0, 5, 3),
    }

    # How many sessions' last change results the plugin keeps.
    LAST_CHANGE_SESSIONS = 16

    def _handlers(self) -> Dict[str, Any]:
        """The mock's command surface, built once. describe_capabilities reports
        it, the same way the plugin reports its reflected dispatch table."""
        if self._handler_table is not None:
            return self._handler_table

        self._handler_table = {
            "get_document_summary": self._get_document_summary,
            "get_context": self._get_context,
            "set_camera": self._set_camera,
            "zoom_to": self._zoom_to,
            "get_objects": self._get_objects,
            "create_object": self._create_object,
            "create_objects": self._create_objects,
            "get_object_info": self._get_object_info,
            "get_object_attributes": self._get_object_attributes,
            "update_object_attributes": self._update_object_attributes,
            "analyze_objects": self._analyze_objects,
            "measure_objects": self._measure_objects,
            "section_profile": self._section_profile,
            "modify_object": self._modify_object,
            "modify_objects": self._modify_objects,
            "delete_object": self._delete_object,
            "select_objects": self._select_objects,
            "create_layer": self._create_layer,
            "delete_layer": self._delete_layer,
            "get_or_set_current_layer": self._get_or_set_current_layer,
            "undo": self._undo,
            "redo": self._redo,
            "begin_undo_group": self._begin_undo_group,
            "end_undo_group": self._end_undo_group,
            "get_last_change_result": self._get_last_change_result,
            "save_document_copy": self._save_document_copy,
            "boolean_union": self._boolean_union,
            "boolean_difference": self._boolean_difference,
            "boolean_intersection": self._boolean_intersection,
            "run_command": self._run_command,
            "get_commands": self._get_commands,
            "describe_capabilities": self._describe_capabilities,
            "execute_rhinoscript_python_code": self._execute_script,
            "execute_rhinocommon_csharp_code": self._execute_csharp,
            "capture_viewport": self._capture_viewport,
            "loft": self._loft,
            "extrude_curve": self._extrude_curve,
            "sweep1": self._sweep1,
            "offset_curve": self._offset_curve,
            "pipe": self._pipe,
            "extrude_profile": self._extrude_profile,
            "array_linear": self._array_linear,
            "contour_curves": self._contour_curves,
        }
        version = tuple(int(p) for p in self.plugin_version.split("-")[0].split("."))
        for name, added in self.COMMANDS_ADDED.items():
            if version < added:
                del self._handler_table[name]
        return self._handler_table

    def _process_command(self, command: Dict[str, Any]) -> Dict[str, Any]:
        """Run a command and keep its response as the session's last change
        result when it is a change, mirroring the plugin's ExecuteCommand."""
        response = self._run_command_once(command)
        cmd_type = command.get("type", "")
        session = getattr(self._client, "session", None)
        params = command.get("params") or {}
        is_preview = bool(params.get("dry_run") or params.get("validate_only"))
        if session and cmd_type in self._MUTATING_COMMANDS and not is_preview:
            self.last_changes.pop(session, None)
            self.last_changes[session] = {
                "command": cmd_type,
                "response": response,
                "finished_at": time.monotonic(),
                "document_name": self.document_name,
            }
            while len(self.last_changes) > self.LAST_CHANGE_SESSIONS:
                self.last_changes.pop(next(iter(self.last_changes)))
        return response

    def _get_last_change_result(self, params: Dict) -> Dict:
        session = getattr(self._client, "session", None)
        kept = self.last_changes.get(session) if session else None
        if not kept:
            return {
                "found": False,
                "message": "No change result is kept for this session."
                if session
                else "Change results are kept only for clients that send a session token.",
            }
        response = kept["response"]
        answer = {
            "found": True,
            "command": kept["command"],
            "status": response["status"],
            "seconds_ago": round(time.monotonic() - kept["finished_at"], 1),
            "document_name": kept["document_name"],
        }
        if response["status"] == "success":
            answer["result"] = response.get("result")
        else:
            answer["error"] = {
                k: response[k] for k in ("message", "code", "guidance") if k in response
            }
        answer["message"] = (
            f"Last change by this session: '{kept['command']}', {response['status']}."
        )
        return answer

    SAVE_COPY_INVALID_ID_CAP = 50

    def _save_document_copy(self, params: Dict) -> Dict:
        """Write a small stand-in file for the document, with SaveDocumentCopy.cs's
        refusals and its stage, read back, publish order. An object with
        "valid": False stands in for invalid geometry. Setting
        fail_save_read_back makes the read-back fail after the staging write."""
        path = params.get("path")
        if not isinstance(path, str) or not path.strip():
            raise MockRhinoError(
                "invalid_argument",
                "save_document_copy needs a path",
                "Pass path as an absolute .3dm path on the Rhino host, for example "
                "/Users/name/Models/part.3dm.",
            )
        if path.startswith("~"):
            raise MockRhinoError(
                "invalid_argument",
                f"Path '{path}' starts with ~, which is not expanded on the Rhino host",
                "Pass the full absolute path, for example /Users/name/Models/part.3dm.",
            )
        if not os.path.isabs(path):
            raise MockRhinoError(
                "invalid_argument",
                f"Path '{path}' is not an absolute path on the Rhino host",
                "Pass an absolute path such as /Users/name/Models/part.3dm or "
                "C:\\Models\\part.3dm.",
            )
        if not path.lower().endswith(".3dm"):
            raise MockRhinoError(
                "invalid_argument",
                f"Path '{path}' does not end in .3dm",
                "Pass a path that ends in .3dm; this command writes Rhino's native "
                "format only.",
            )
        destination = os.path.abspath(path)
        directory = os.path.dirname(destination)
        if not os.path.isdir(directory):
            raise MockRhinoError(
                "not_found",
                f"Folder '{directory}' does not exist on the Rhino host",
                "Pass a path inside an existing folder on the machine Rhino runs on; "
                "this command does not create folders.",
            )
        if os.path.isdir(destination):
            raise MockRhinoError(
                "invalid_argument",
                f"Path '{destination}' is a folder on the Rhino host, not a file",
                "Pass a file path that ends in .3dm.",
            )
        overwrite = bool(params.get("overwrite"))
        overwritten = os.path.exists(destination)
        if overwritten and not overwrite:
            raise MockRhinoError(
                "invalid_argument",
                f"File '{destination}' already exists on the Rhino host; it was left "
                "unchanged",
                "Pass overwrite=true to replace it, or choose another path.",
            )

        stem = os.path.splitext(os.path.basename(destination))[0]
        staging = os.path.join(directory, f"{stem}.{uuid.uuid4().hex[:8]}.staging.3dm")
        try:
            document = [
                {"id": oid, "type": obj.get("type", "UNKNOWN"), "valid": obj.get("valid", True)}
                for oid, obj in self.objects.items()
            ]
            with open(staging, "w", encoding="utf-8") as f:
                json.dump({"units": "Millimeters", "objects": document}, f)

            if self.fail_save_read_back:
                raise MockRhinoError(
                    "rhino_error",
                    f"The copy written for '{destination}' on the Rhino host could not "
                    "be read back: the written file is not a readable .3dm archive. "
                    "Nothing was published and any existing file was left unchanged",
                    "Retry once; if it fails again, save to another folder on the "
                    "Rhino host and check its free space.",
                )
            with open(staging, encoding="utf-8") as f:
                read_back = json.load(f)

            counts: Dict[str, int] = {}
            for obj in read_back["objects"]:
                counts[obj["type"]] = counts.get(obj["type"], 0) + 1
            invalid = [obj["id"] for obj in read_back["objects"] if not obj["valid"]]
            listed = invalid[: self.SAVE_COPY_INVALID_ID_CAP]

            os.replace(staging, destination)
            return {
                "path": destination,
                "overwritten": overwritten,
                "file_size_bytes": os.path.getsize(destination),
                "archive": {
                    "units": read_back["units"],
                    "file_version": 8,
                    "object_count": len(read_back["objects"]),
                    "counts_by_type": counts,
                },
                "geometry_validity": {
                    "valid_count": len(read_back["objects"]) - len(invalid),
                    "invalid_count": len(invalid),
                    "invalid_object_ids": listed,
                    "invalid_ids_truncated": len(invalid) > len(listed),
                },
            }
        finally:
            if os.path.exists(staging):
                os.remove(staging)

    def _run_command_once(self, command: Dict[str, Any]) -> Dict[str, Any]:
        """Process a command and return a response."""
        cmd_type = command.get("type", "")
        params = command.get("params", {})
        self.received_commands.append(cmd_type)
        self.received_params[cmd_type] = params

        handler = self._handlers().get(cmd_type)
        if not handler:
            return {"status": "error", "message": f"Unknown command: {cmd_type}"}

        # The plugin's idle timer, checked lazily: only the owner's commands keep
        # a group alive.
        group = self.undo_group
        if group and time.monotonic() - group["last_command_at"] >= group["idle_timeout"]:
            self._close_undo_group("idle_timeout")
        elif group and group["owner"] == self._caller():
            group["last_command_at"] = time.monotonic()

        if self.legacy_plugin:
            # An old plugin has no notion of dry_run, so it drops the unknown
            # param and runs the command for real.
            params = {k: v for k, v in params.items() if k != "dry_run"}

        # dry_run is a preview only the declaring commands honor; reject it on any
        # other command up front, exactly as the plugin dispatcher does.
        dry_run_requested = bool(params.get("dry_run"))
        if dry_run_requested and cmd_type not in self.SUPPORTS_DRY_RUN:
            return {"status": "error", "message": f"Command {cmd_type} does not support dry_run"}

        try:
            # Mirror the plugin: when the client asks for a delta, snapshot the
            # object id set around a mutating handler and attach what changed. A
            # supported dry_run previews the result and changes nothing, so it
            # carries no delta or health.
            is_preview = dry_run_requested and cmd_type in self.SUPPORTS_DRY_RUN
            track_delta = bool(command.get("include_delta")) and (
                cmd_type in self._MUTATING_COMMANDS
            ) and not is_preview
            track_health = bool(command.get("include_health")) and (
                cmd_type in self._MUTATING_COMMANDS
            ) and not is_preview
            before = set(self.objects.keys()) if (track_delta or track_health) else None
            if self.undo_group and cmd_type in self._MUTATING_COMMANDS - self._MANAGES_UNDO:
                self.undo_group["command_count"] += 1
            result = handler(params)
            if isinstance(result, dict) and (track_delta or track_health):
                after = set(self.objects.keys())
                if track_delta:
                    result["_delta"] = self._build_delta(before, after)
                if track_health:
                    result["_health"] = self._build_health(before, after)
            last = self.undo_group_ended_unasked
            if (
                isinstance(result, dict)
                and cmd_type in self._MUTATING_COMMANDS - self._MANAGES_UNDO
                and last
                and not last["told"]
                and last["owner"] == self._caller()
            ):
                last["told"] = True
                result["_undo_group"] = {
                    **last["summary"],
                    "message": f"Undo group '{last['summary']['name']}' ended.",
                }
            return {"status": "success", "result": result}
        except MockRhinoError as e:
            response = {"status": "error", "message": str(e), "code": e.code}
            if e.guidance:
                response["guidance"] = e.guidance
            return response
        except Exception as e:
            return {"status": "error", "message": str(e)}

    _DELTA_ID_CAP = 50

    def _build_delta(self, before: set, after: set) -> Dict:
        """Mirror the plugin's BuildDelta: exact counts always, id arrays only
        when within the cap, truncated flag when one is dropped."""
        created = [k for k in after if k not in before]
        deleted = [k for k in before if k not in after]
        delta = {
            "created_count": len(created),
            "deleted_count": len(deleted),
            "count_before": len(before),
            "count_after": len(after),
        }
        truncated = False
        if len(created) <= self._DELTA_ID_CAP:
            delta["created_ids"] = created
        else:
            truncated = True
        if len(deleted) <= self._DELTA_ID_CAP:
            delta["deleted_ids"] = deleted
        else:
            truncated = True
        delta["truncated"] = truncated
        return delta

    def _build_health(self, before: set, after: set) -> Dict:
        """Mirror the plugin's BuildHealth shape over the created objects. The
        mock holds no real geometry, so every created object is treated as valid;
        this exercises the wiring and the all-clear shape. The invalid path is
        covered by the C# unit test, the live test, and the schema test."""
        created = [k for k in after if k not in before]
        return {
            "checked_count": len(created),
            "invalid_count": 0,
            "issues": [],
            "truncated": False,
        }

    def _hidden_object_count(self) -> int:
        return sum(1 for o in self.objects.values() if not o.get("visible", True))

    def _get_document_summary(self, params: Dict) -> Dict:
        """Return document summary."""
        # Count objects by type
        type_counts = {}
        layer_counts = {}
        for obj in self.objects.values():
            obj_type = obj.get("type", "UNKNOWN")
            type_counts[obj_type] = type_counts.get(obj_type, 0) + 1
            layer = obj.get("layer", "Default")
            layer_counts[layer] = layer_counts.get(layer, 0) + 1

        return {
            "meta_data": {"name": "mock.3dm", "units": "Millimeters", "tolerance": 0.001},
            "object_count": len(self.objects) - self._hidden_object_count(),
            "hidden_object_count": self._hidden_object_count(),
            "objects_by_type": type_counts,
            "objects_by_layer": layer_counts,
            "objects_by_layer_path": dict(layer_counts),
            "model_bounding_box": [[0, 0, 0], [100, 100, 100]] if self.objects else None,
            "layer_count": len(self.layers),
            "layer_hierarchy": [
                {"id": layer["id"], "name": layer["name"], "full_path": layer["name"],
                 "object_count": layer_counts.get(layer["name"], 0), "children": []}
                for layer in self.layers.values()
            ]
        }

    @staticmethod
    def _viewport(projection: str, location: list, up: list) -> Dict[str, Any]:
        return {
            "projection": projection,
            "display_mode": "Shaded" if projection == "perspective" else "Wireframe",
            "camera_location": location,
            "camera_target": [0.0, 0.0, 0.0],
            "camera_up": up,
            "lens_length": 50.0,
        }

    VIEWPORT_NOT_FOUND_GUIDANCE = (
        "Omit viewport to use the active one, or pass a viewport name such as "
        "Perspective, Top, Front or Right."
    )
    SET_CAMERA_FIELDS = ("location", "target", "up", "lens_length", "projection")

    def _find_viewport(self, params: Dict) -> str:
        """Viewport name from params, default active, matched case-insensitively
        like the plugin's ResolveViewport."""
        wanted = params.get("viewport")
        if not wanted:
            return self.active_viewport
        for name in self.viewports:
            if name.lower() == wanted.lower():
                return name
        raise MockRhinoError(
            "not_found", f"Viewport '{wanted}' not found", self.VIEWPORT_NOT_FOUND_GUIDANCE
        )

    def _viewport_state(self, name: str) -> Dict[str, Any]:
        """The viewport state the plugin's shared ViewportState helper reports."""
        view = self.viewports[name]
        return {
            "viewport_name": name,
            "projection": view["projection"],
            "display_mode": view["display_mode"],
            "camera_location": list(view["camera_location"]),
            "camera_target": list(view["camera_target"]),
            "camera_up": list(view["camera_up"]),
            "lens_length": view["lens_length"],
        }

    def _set_camera(self, params: Dict) -> Dict:
        """Change the named or active viewport's camera fields that are given."""
        if not any(params.get(field) is not None for field in self.SET_CAMERA_FIELDS):
            raise MockRhinoError(
                "invalid_argument",
                "set_camera needs at least one of location, target, up, lens_length "
                "or projection",
                "Pass the camera fields to change; to frame objects use zoom_to instead.",
            )
        name = self._find_viewport(params)
        view = self.viewports[name]
        for field, key in (("location", "camera_location"), ("target", "camera_target"),
                           ("up", "camera_up"), ("lens_length", "lens_length"),
                           ("projection", "projection")):
            if params.get(field) is not None:
                view[key] = params[field]
        return self._viewport_state(name)

    def _zoom_targets(self, params: Dict) -> list:
        """The objects a zoom_to target covers, with ZoomTo.cs's refusals."""
        target = params.get("target")
        for kind in ("object_ids", "layer"):
            if target == kind and not params.get(kind):
                raise MockRhinoError(
                    "invalid_argument",
                    f"target '{kind}' needs {kind}",
                    f"Pass {kind}, or use target 'all' or 'selection'.",
                )
        if target == "all":
            return [o for o in self.objects.values() if o.get("visible", True)]
        if target == "selection":
            selected = [self.objects[i] for i in self.selected_ids if i in self.objects]
            if not selected:
                raise MockRhinoError(
                    "invalid_argument",
                    "Nothing is selected to zoom to",
                    "Select objects first with select_objects, or use target 'all', "
                    "'object_ids' or 'layer'.",
                )
            return selected
        if target == "object_ids":
            for obj_id in params["object_ids"]:
                if obj_id not in self.objects:
                    raise MockRhinoError(
                        "not_found", f"Object not found: {obj_id}",
                        self.OBJECT_NOT_FOUND_GUIDANCE,
                    )
            return [self.objects[i] for i in params["object_ids"]]
        if target == "layer":
            layer = params["layer"]
            if layer not in self.layers:
                raise MockRhinoError(
                    "not_found", f"Layer '{layer}' not found", self.LAYER_NOT_FOUND_GUIDANCE
                )
            return [o for o in self.objects.values() if o.get("layer") == layer]
        raise MockRhinoError(
            "invalid_argument",
            f"Unknown zoom target '{target}'",
            "Pass target 'all', 'selection', 'object_ids' or 'layer'.",
        )

    def _zoom_to(self, params: Dict) -> Dict:
        """Frame the named or active viewport on the target's bounding box: the
        camera target moves to the box centre and the view direction is kept."""
        covered = self._zoom_targets(params)
        name = self._find_viewport(params)
        if not covered:
            raise MockRhinoError(
                "invalid_argument",
                "Nothing to zoom to: the target covers no visible objects",
                "Create or show objects first, or pick another target.",
            )
        boxes = [o["bounding_box"] for o in covered]
        lo = [min(b[0][axis] for b in boxes) for axis in range(3)]
        hi = [max(b[1][axis] for b in boxes) for axis in range(3)]
        centre = [(lo[axis] + hi[axis]) / 2 for axis in range(3)]

        view = self.viewports[name]
        offset = [view["camera_location"][a] - view["camera_target"][a] for a in range(3)]
        view["camera_target"] = centre
        view["camera_location"] = [centre[a] + offset[a] for a in range(3)]
        return {
            **self._viewport_state(name),
            "bounding_box": {"min": lo, "max": hi},
            "object_count": len(covered),
        }

    def _scene_bounding_box(self) -> Optional[Dict]:
        """Union of every object's box as {min, max}, None for an empty document."""
        if not self.objects:
            return None
        boxes = [o["bounding_box"] for o in self.objects.values()]
        return {
            "min": [min(b[0][axis] for b in boxes) for axis in range(3)],
            "max": [max(b[1][axis] for b in boxes) for axis in range(3)],
        }

    def _get_context(self, params: Dict) -> Dict:
        """Bounded grounding snapshot, mirroring GetContext.cs: top 8 types by
        count, first 20 selected ids, no hierarchy or per-layer counts."""
        type_counts: Dict[str, int] = {}
        for obj in self.objects.values():
            obj_type = obj.get("type", "UNKNOWN")
            type_counts[obj_type] = type_counts.get(obj_type, 0) + 1
        top_types = sorted(type_counts.items(), key=lambda kv: kv[1], reverse=True)[:8]

        selected = [i for i in self.selected_ids if i in self.objects]
        bbox = self._scene_bounding_box()
        return {
            "document_name": self.document_name,
            "document_path": f"/mock/{self.document_name}" if self.document_name else None,
            "units": "Millimeters",
            "absolute_tolerance": 0.001,
            "angle_tolerance": 1.0,
            "current_layer": self.current_layer,
            "layer_count": len(self.layers),
            "object_count": len(self.objects) - self._hidden_object_count(),
            "hidden_object_count": self._hidden_object_count(),
            "objects_by_type": dict(top_types),
            "selection_count": len(selected),
            "selected_ids": selected[:20],
            "viewport": {"name": self.active_viewport, **self._viewport_state(self.active_viewport)},
            "scene_bounding_box": bbox,
            "grasshopper_definition_count": 0,
        }

    def _get_objects(self, params: Dict) -> Dict:
        """Return objects with filtering and pagination."""
        offset = params.get("offset", 0)
        limit = params.get("limit", 50)
        layer_filter = params.get("layer_filter")
        type_filter = params.get("type_filter")

        ids = params.get("ids")
        selected_only = params.get("selected_only", False)
        include_hidden = params.get("include_hidden", False)
        include_locked = params.get("include_locked", True)
        # Filter objects. Like the plugin's default enumerator, locked objects
        # are listed and hidden ones are not unless asked for.
        filtered = list(self.objects.values())
        if not include_hidden:
            filtered = [o for o in filtered if o.get("visible", True)]
        if not include_locked:
            filtered = [o for o in filtered if not o.get("locked", False)]
        if selected_only:
            selected = set(self.selected_ids)
            filtered = [o for o in filtered if o["id"] in selected]
        if ids is not None:
            wanted = {i.lower() for i in ids}
            filtered = [o for o in filtered if o["id"].lower() in wanted]
        if layer_filter:
            filtered = [o for o in filtered if o.get("layer") == layer_filter]
        if type_filter:
            filtered = [o for o in filtered if o.get("type", "").upper() == type_filter.upper()]

        total = len(filtered)
        paged = filtered[offset:offset + limit]

        return {
            "objects": paged,
            "total_matching": total,
            "offset": offset,
            "limit": limit,
            "has_more": offset + len(paged) < total
        }

    def _require_layer(self, name: str):
        """not_found with the plugin's guidance unless the layer exists. Mock
        layers are flat, so a name is also its full path."""
        if name.lower() not in {n.lower() for n in self.layers}:
            raise MockRhinoError(
                "not_found", f"Layer '{name}' not found", self.LAYER_NOT_FOUND_GUIDANCE
            )

    def _create_object(self, params: Dict) -> Dict:
        """Create a mock object."""
        obj_id = str(uuid.uuid4())
        obj_type = params.get("type", "BOX")
        name = params.get("name", f"{obj_type}_{len(self.objects)}")

        obj = {
            "id": obj_id,
            "name": name,
            "type": obj_type,
            "layer": self.current_layer,
            "color": {"r": 0, "g": 0, "b": 0},
            "material_index": -1,
            "material_source": "MaterialFromLayer",
            "color_source": "ColorFromLayer",
            "visible": True,
            "locked": False,
            "user_strings": {},
            "bounding_box": [[-1, -1, -1], [1, 1, 1]],
            "geometry": params.get("params", {})
        }

        if params.get("color"):
            color = params["color"]
            obj["color"] = {"r": color[0], "g": color[1], "b": color[2]}
            obj["color_source"] = "ColorFromObject"

        self.objects[obj_id] = obj
        self._push_undo(("delete", obj_id))

        return obj

    def _create_objects(self, params: Dict) -> Dict:
        """Create multiple objects."""
        results = {}
        success_count = 0
        failure_count = 0
        errors = []

        for key, obj_params in params.items():
            try:
                result = self._create_object(obj_params)
                results[key] = result
                success_count += 1
            except Exception as e:
                results[key] = {"status": "error", "error": str(e)}
                errors.append({"name": key, "error": str(e)})
                failure_count += 1

        return {
            "objects": results,
            "success_count": success_count,
            "failure_count": failure_count,
            "total": success_count + failure_count,
            "errors": errors
        }

    def _get_object_info(self, params: Dict) -> Dict:
        """Get object info by ID or name."""
        obj_id = params.get("id")
        name = params.get("name")

        if obj_id and obj_id in self.objects:
            return self.objects[obj_id]

        if name:
            for obj in self.objects.values():
                if obj["name"] == name:
                    return obj

        raise MockRhinoError(
            "not_found",
            f"Object not found: {obj_id or name}",
            self.OBJECT_NOT_FOUND_GUIDANCE,
        )

    def _object_attributes_payload(self, obj: Dict) -> Dict:
        """Return the compact attribute payload used by the real plugin."""
        layer_name = obj.get("layer", "Default")
        layer = self.layers.get(layer_name, {"id": "", "name": layer_name})
        visible = obj.get("visible", True)
        locked = obj.get("locked", False)
        return {
            "id": obj["id"],
            "name": obj.get("name", ""),
            "type": obj.get("type", "UNKNOWN"),
            "layer": {
                "index": 0,
                "id": layer.get("id", ""),
                "name": layer_name,
                "full_path": layer_name,
            },
            "color": obj.get("color", {"r": 0, "g": 0, "b": 0}),
            "color_source": obj.get("color_source", "ColorFromLayer"),
            "material_index": obj.get("material_index", -1),
            "material_source": obj.get("material_source", "MaterialFromLayer"),
            "visible": visible,
            "locked": locked,
            "hidden": not visible,
            "normal": visible and not locked,
            "user_strings": obj.get("user_strings", {}),
        }

    def _get_object_attributes(self, params: Dict) -> Dict:
        """Get lightweight object attributes."""
        return self._object_attributes_payload(self._get_object_info(params))

    def _update_object_attributes(self, params: Dict) -> Dict:
        """Update lightweight object attributes."""
        update_keys = {
            "new_name",
            "layer",
            "color",
            "material_index",
            "visible",
            "locked",
            "user_strings",
            "delete_user_strings",
            "clear_user_strings",
        }
        if not any(key in params for key in update_keys):
            raise Exception("update_object_attributes requires at least one attribute update.")
        if params.get("visible") is False and params.get("locked") is True:
            raise Exception("Object cannot be hidden and locked at the same time.")

        obj = self._get_object_info(params)
        if params.get("visible") is False and obj.get("locked") is True and params.get("locked") is not False:
            raise Exception("Locked objects cannot be hidden; set locked=false in the same update.")

        if "new_name" in params:
            obj["name"] = params["new_name"]
        if "layer" in params:
            layer = params["layer"]
            if layer not in self.layers:
                raise Exception(f"Layer '{layer}' not found.")
            obj["layer"] = layer
        if "color" in params:
            color = params["color"]
            obj["color"] = {"r": color[0], "g": color[1], "b": color[2]}
            obj["color_source"] = "ColorFromObject"
        if "material_index" in params:
            obj["material_index"] = params["material_index"]
            obj["material_source"] = "MaterialFromLayer" if params["material_index"] == -1 else "MaterialFromObject"

        user_strings = obj.setdefault("user_strings", {})
        if params.get("clear_user_strings"):
            user_strings.clear()
        for key in params.get("delete_user_strings", []):
            user_strings.pop(key, None)
        for key, value in params.get("user_strings", {}).items():
            if value is None:
                user_strings.pop(key, None)
            elif isinstance(value, (dict, list)):
                raise Exception("User string values must be strings, numbers, booleans, or null.")
            else:
                user_strings[key] = str(value).lower() if isinstance(value, bool) else str(value)

        if "locked" in params and params["locked"] is False:
            obj["locked"] = False
        if "visible" in params:
            obj["visible"] = params["visible"]
        if "locked" in params and params["locked"] is True:
            obj["visible"] = True
            obj["locked"] = True

        self.objects[obj["id"]] = obj
        return self._object_attributes_payload(obj)

    def _analyze_objects(self, params: Dict) -> Dict:
        """Analyze mock object validity and simple geometry measurements."""
        selectors = [
            "id" in params,
            "name" in params,
            "object_ids" in params,
            params.get("selected") is True,
        ]
        if sum(1 for selector in selectors if selector) != 1:
            raise Exception("analyze_objects requires exactly one of id, name, object_ids, or selected=true.")

        if params.get("selected") is True:
            targets = []
        elif "object_ids" in params:
            if len(params["object_ids"]) == 0:
                raise Exception("analyze_objects object_ids must contain at least one id.")
            targets = [self._get_object_info({"id": obj_id}) for obj_id in params["object_ids"]]
        else:
            targets = [self._get_object_info(params)]

        analyses = [self._analysis_payload(obj) for obj in targets]
        return {"object_count": len(analyses), "analyses": analyses}

    def _measure_objects(self, params: Dict) -> Dict:
        """Spatial relationship between two objects. The mock has no real
        geometry, so it reports the bbox method only, mirroring the plugin's
        bounding-box gap math."""
        ids = params.get("object_ids", [])
        if len(ids) != 2:
            raise Exception("measure_objects requires object_ids with exactly two object ids.")
        a = self.objects.get(ids[0])
        b = self.objects.get(ids[1])
        if a is None or b is None:
            raise Exception("measure_objects: object not found.")
        gap = self._bbox_gap(
            a.get("bounding_box", [[0, 0, 0], [0, 0, 0]]),
            b.get("bounding_box", [[0, 0, 0], [0, 0, 0]]),
        )
        return {
            "object_a": ids[0],
            "object_b": ids[1],
            "clash": gap <= 1e-9,
            "intersection_count": 0,
            "bbox_gap": gap,
            "method": "bbox",
        }

    def _bbox_gap(self, a, b) -> float:
        gx = max(0.0, max(a[0][0] - b[1][0], b[0][0] - a[1][0]))
        gy = max(0.0, max(a[0][1] - b[1][1], b[0][1] - a[1][1]))
        gz = max(0.0, max(a[0][2] - b[1][2], b[0][2] - a[1][2]))
        return (gx * gx + gy * gy + gz * gz) ** 0.5

    def _analysis_payload(self, obj: Dict) -> Dict:
        bbox = obj.get("bounding_box", [[0, 0, 0], [0, 0, 0]])
        dims = [
            bbox[1][0] - bbox[0][0],
            bbox[1][1] - bbox[0][1],
            bbox[1][2] - bbox[0][2],
        ]
        return {
            "id": obj["id"],
            "name": obj.get("name", ""),
            "type": obj.get("type", "UNKNOWN"),
            "layer": obj.get("layer", "Default"),
            "valid": True,
            "validity_log": None,
            "bounding_box": bbox,
            "bbox_dimensions": dims,
            "metrics": self._analysis_metrics(obj),
        }

    def _analysis_metrics(self, obj: Dict) -> Dict:
        obj_type = obj.get("type", "UNKNOWN").upper()
        geometry = obj.get("geometry", {})
        if obj_type == "LINE":
            start = geometry.get("start", [0, 0, 0])
            end = geometry.get("end", [0, 0, 0])
            length = sum((end[i] - start[i]) ** 2 for i in range(3)) ** 0.5
            return {
                "length": length,
                "is_closed": False,
                "start_point": start,
                "end_point": end,
            }
        if obj_type == "BOX":
            width = geometry.get("width", 1)
            length = geometry.get("length", 1)
            height = geometry.get("height", 1)
            return {
                "is_solid": True,
                "volume": width * length * height,
                "face_count": 6,
                "edge_count": 12,
                "vertex_count": 8,
                "naked_edge_count": 0,
            }
        return {}

    def _section_profile(self, params: Dict) -> Dict:
        """Cross-section measurement. The mock has no real geometry to slice, so
        it returns the contract shape with zeroed measurements; exact areas come
        from the live Rhino test. Verifies selector and plane/profile wiring."""
        targets = self._resolve_section_targets(params)

        has_plane = isinstance(params.get("plane"), dict)
        has_profile = isinstance(params.get("profile"), dict)
        if has_plane == has_profile:
            raise Exception("section_profile requires exactly one of plane or profile.")

        if has_plane:
            origin, normal = self._plane_origin_normal(params["plane"])
            profiles = [
                {
                    "id": obj["id"],
                    "name": obj.get("name", ""),
                    "type": obj.get("type", "UNKNOWN"),
                    "section_area": 0.0,
                    "loop_count": 0,
                    "loops": [],
                }
                for obj in targets
            ]
            return {
                "mode": "plane",
                "object_count": len(targets),
                "plane": {"origin": origin, "normal": normal},
                "total_section_area": 0.0,
                "total_loop_count": 0,
                "profiles": profiles,
            }

        profile = params["profile"]
        axis = profile.get("axis")
        if axis not in ("X", "Y", "Z"):
            raise Exception("section_profile profile axis must be 'X', 'Y', or 'Z'.")
        count = profile.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 2 or count > 100:
            raise Exception("section_profile profile count must be an integer in [2, 100].")

        axis_idx = {"X": 0, "Y": 1, "Z": 2}[axis]
        lo, hi = self._selection_axis_extent(targets, axis_idx)
        if "start" in profile:
            lo = profile["start"]
        if "end" in profile:
            hi = profile["end"]
        if hi < lo:
            lo, hi = hi, lo
        span = hi - lo
        sections = [
            {
                "position": lo + span * (i + 0.5) / count,
                "total_section_area": 0.0,
                "loop_count": 0,
            }
            for i in range(count)
        ]
        return {
            "mode": "profile",
            "object_count": len(targets),
            "axis": axis,
            "count": count,
            "sections": sections,
        }

    def _resolve_section_targets(self, params: Dict) -> list:
        selectors = [
            "id" in params,
            "name" in params,
            "object_ids" in params,
            params.get("selected") is True,
        ]
        if sum(1 for s in selectors if s) != 1:
            raise Exception(
                "section_profile requires exactly one of id, name, object_ids, or selected=true."
            )
        if params.get("selected") is True:
            return list(self.objects.values())
        if "object_ids" in params:
            if len(params["object_ids"]) == 0:
                raise Exception("section_profile object_ids must contain at least one id.")
            return [self._get_object_info({"id": oid}) for oid in params["object_ids"]]
        return [self._get_object_info(params)]

    def _plane_origin_normal(self, spec: Dict):
        if "axis" in spec and "value" in spec:
            axis = spec["axis"]
            if axis not in ("X", "Y", "Z"):
                raise Exception("section_profile plane axis must be 'X', 'Y', or 'Z'.")
            idx = {"X": 0, "Y": 1, "Z": 2}[axis]
            origin = [0.0, 0.0, 0.0]
            origin[idx] = float(spec["value"])
            normal = [0.0, 0.0, 0.0]
            normal[idx] = 1.0
            return origin, normal
        if "origin" in spec and "normal" in spec:
            n = spec["normal"]
            mag = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** 0.5
            if mag == 0:
                raise Exception("section_profile plane normal must be a non-zero vector.")
            return [float(x) for x in spec["origin"]], [n[0] / mag, n[1] / mag, n[2] / mag]
        raise Exception("section_profile plane requires {axis, value} or {origin, normal}.")

    def _selection_axis_extent(self, targets: list, axis_idx: int):
        mins, maxs = [], []
        for obj in targets:
            bb = obj.get("bounding_box", [[0, 0, 0], [0, 0, 0]])
            mins.append(bb[0][axis_idx])
            maxs.append(bb[1][axis_idx])
        if not mins:
            raise Exception("Cannot derive a profile span: the selection has no valid bounding box.")
        return min(mins), max(maxs)

    def _modify_object(self, params: Dict) -> Dict:
        """Modify an object."""
        obj = self._get_object_info(params)
        obj_id = obj["id"]

        if params.get("new_name"):
            obj["name"] = params["new_name"]
        if params.get("new_color"):
            color = params["new_color"]
            obj["color"] = {"r": color[0], "g": color[1], "b": color[2]}
        if params.get("visible") is not None:
            if obj.get("locked") and not params["visible"]:
                raise MockRhinoError(
                    "invalid_argument",
                    f"Object '{obj_id}' is locked, and Rhino cannot hide a locked object",
                    "Call update_object_attributes with locked=false and "
                    "visible=false instead.",
                )
            obj["visible"] = params["visible"]

        self.objects[obj_id] = obj
        return obj

    def _delete_object(self, params: Dict) -> Dict:
        """Delete an object. Mirrors the C# handler's contract:
        - all=true returns {deleted, count, scope: "all"} and rejects mixed selectors.
        - id/name return {id, name, deleted}.
        """
        all_flag = params.get("all") is True
        has_selector = ("id" in params) or ("name" in params)
        if all_flag and has_selector:
            raise Exception("delete_object: 'all' cannot be combined with 'id' or 'name'.")
        if all_flag:
            # Like the plugin since issue #89: one undoable step, not a Clear().
            count = len(self.objects)
            if count:
                self._push_undo(("delete_all", list(self.objects)))
            self.objects.clear()
            return {"deleted": True, "count": count, "scope": "all"}
        if not has_selector:
            raise Exception("delete_object requires id, name, or all=true.")

        obj = self._get_object_info(params)
        obj_id = obj["id"]
        del self.objects[obj_id]
        return {"id": obj_id, "name": obj["name"], "deleted": True}

    def _select_objects(self, params: Dict) -> Dict:
        """Select objects with the same and/or semantics as the C# handler
        for name and color. Rejects invalid filters_type so wrapper tests
        catch shape regressions.

        Note: this mock doesn't model Rhino user-string attributes, so
        custom-attribute filters never match here. Integration tests for
        custom-attribute selection should target the real plugin instead.
        """
        filters = params.get("filters", {})
        filters_type = params.get("filters_type", "and")
        if filters_type not in ("and", "or"):
            raise Exception(f"Invalid filters_type '{filters_type}': expected 'and' or 'or'.")

        name_values = filters.get("name")
        color = filters.get("color")
        ids = filters.get("ids")
        layer = filters.get("layer")
        types = filters.get("type")
        if isinstance(types, str):
            types = [types]
        hidden = filters.get("hidden")
        locked = filters.get("locked")
        # Refused before the selection changes, like the plugin.
        if layer is not None:
            self._require_layer(layer)
        for obj_id in ids or []:
            if obj_id.lower() not in {i.lower() for i in self.objects}:
                raise MockRhinoError(
                    "not_found", f"Object not found: {obj_id}",
                    self.OBJECT_NOT_FOUND_GUIDANCE,
                )
        custom = {
            k: v for k, v in filters.items()
            if k not in ("name", "color", "ids", "layer", "type", "hidden", "locked")
        }

        def color_matches(o):
            c = o.get("color", {})
            return [c.get("r"), c.get("g"), c.get("b")] == color

        # One predicate per present built-in key, like the plugin.
        checks = []
        if name_values is not None:
            checks.append(lambda o: o.get("name") in name_values)
        if color is not None:
            checks.append(color_matches)
        if ids is not None:
            wanted = {i.lower() for i in ids}
            checks.append(lambda o: o["id"].lower() in wanted)
        if layer is not None:
            checks.append(lambda o: o.get("layer", "").lower() == layer.lower())
        if types is not None:
            wanted_types = {t.upper() for t in types}
            checks.append(lambda o: o.get("type", "").upper() in wanted_types)
        if hidden is not None:
            checks.append(lambda o: (not o.get("visible", True)) == hidden)
        if locked is not None:
            checks.append(lambda o: bool(o.get("locked", False)) == locked)

        # Candidates, like the plugin's ObjectEnumeratorSettings: normal objects,
        # plus hidden or locked ones only when the filter asks for them.
        def candidate(o):
            if not o.get("visible", True):
                return hidden is True
            if o.get("locked", False):
                return locked is True
            return True

        matched = []
        for obj in self.objects.values():
            if not candidate(obj):
                continue
            if not filters:
                ok = True
            elif filters_type == "and":
                ok = all(check(obj) for check in checks)
                # Custom attribute filtering is not modeled in the mock document.
                # Treat unknown attrs as not-matching to keep AND strict.
                if ok and custom:
                    ok = False
            else:
                ok = any(check(obj) for check in checks)
                # custom attrs not modeled — OR ignores them silently
            if ok:
                matched.append(obj)
        # Rhino cannot select a hidden or locked object; it stays matched only.
        self.selected_ids = [
            o["id"] for o in matched
            if o.get("visible", True) and not o.get("locked", False)
        ]
        return {"count": len(self.selected_ids), "matched": len(matched)}

    def _create_layer(self, params: Dict) -> Dict:
        """Create a layer."""
        layer_id = str(uuid.uuid4())
        name = params.get("name", f"Layer {len(self.layers)}")

        layer = {
            "id": layer_id,
            "name": name,
            "color": {"r": 0, "g": 0, "b": 0},
            "parent": "00000000-0000-0000-0000-000000000000"
        }

        if params.get("color"):
            color = params["color"]
            layer["color"] = {"r": color[0], "g": color[1], "b": color[2]}

        self.layers[name] = layer
        return layer

    def _delete_layer(self, params: Dict) -> Dict:
        """Delete a layer."""
        name = params.get("name")
        if name and name in self.layers:
            # Like Rhino (and the plugin since issue #86): the current layer and
            # one that still holds objects are refused, not reported deleted.
            if name == self.current_layer:
                raise MockRhinoError(
                    "invalid_argument",
                    f"Rhino did not delete layer '{name}': it is the current layer",
                    "Make another layer current with get_or_set_current_layer, "
                    "then call delete_layer again.",
                )
            held = sum(1 for o in self.objects.values() if o.get("layer") == name)
            if held:
                raise MockRhinoError(
                    "invalid_argument",
                    f"Rhino did not delete layer '{name}': it still holds {held} object(s)",
                    "Delete the objects or move them to another layer, then call "
                    "delete_layer again.",
                )
            self.layers.pop(name)
            return {"name": name, "deleted": True}
        raise MockRhinoError(
            "not_found", f"Layer '{name}' not found", self.LAYER_NOT_FOUND_GUIDANCE
        )

    def _get_or_set_current_layer(self, params: Dict) -> Dict:
        """Get or set current layer."""
        if params.get("name"):
            if params["name"] in self.layers:
                self.current_layer = params["name"]
            else:
                raise MockRhinoError(
                    "not_found",
                    f"Layer '{params['name']}' not found",
                    self.LAYER_NOT_FOUND_GUIDANCE,
                )

        return self.layers.get(self.current_layer, {"name": self.current_layer})

    def _push_undo(self, action):
        """Push an action to the undo stack, or into the open undo group."""
        if self.undo_group:
            self.undo_group["actions"].append(action)
            return
        self.undo_stack.append(action)
        self.redo_stack.clear()

    def _refuse_inside_undo_group(self, command: str):
        if self.undo_group:
            raise MockRhinoError(
                "invalid_argument",
                f"{command} is not available while undo group "
                f"'{self.undo_group['name']}' is open",
                "Correct the last change with modify_object or delete_object "
                "instead. After end_undo_group, one undo reverts the whole group.",
            )

    def _begin_undo_group(self, params: Dict) -> Dict:
        """Open one undo record for every change until end_undo_group."""
        name = str(params.get("name") or "").strip().splitlines()
        name = name[0].strip() if name else ""
        if not name:
            raise MockRhinoError(
                "invalid_argument", "begin_undo_group needs a name",
                "Pass a short name for the change.",
            )
        if self.undo_group:
            raise MockRhinoError(
                "invalid_argument",
                f"Undo group '{self.undo_group['name']}' is already open",
                "Undo groups do not nest: call end_undo_group, then begin the next group.",
            )
        idle = params.get("idle_timeout_seconds", 120)
        if isinstance(idle, bool) or not isinstance(idle, int) or not 1 <= idle <= 3600:
            raise MockRhinoError(
                "invalid_argument",
                f"idle_timeout_seconds must be a whole number from 1 to 3600, got {idle}",
                "Leave it out for the default of 120 seconds.",
            )
        now = time.monotonic()
        self.undo_group = {
            "name": name,
            "owner": self._caller(),
            "actions": [],
            "command_count": 0,
            "opened_at": now,
            "last_command_at": now,
            "idle_timeout": idle,
        }
        self.undo_group_ended_unasked = None
        return {
            "name": name,
            "undo_description": f"MCP: {name}",
            "document_name": None,
            "idle_timeout_seconds": idle,
            "message": f"Undo group '{name}' is open.",
        }

    def _end_undo_group(self, params: Dict) -> Dict:
        """End the caller's group; report ended=false when none is open."""
        if not self.undo_group:
            result = {"ended": False, "message": "No undo group is open."}
            last = self.undo_group_ended_unasked
            if last:
                if last["owner"] == self._caller():
                    last["told"] = True
                result["last_group"] = dict(last["summary"])
            return result
        owned = self.undo_group["owner"] == self._caller()
        if not owned and not params.get("force"):
            raise MockRhinoError(
                "invalid_argument",
                f"Undo group '{self.undo_group['name']}' was begun by another client",
                "If that client is gone, call end_undo_group with force=true.",
            )
        summary = self._close_undo_group("requested" if owned else "forced")
        return {"ended": True, **summary, "message": f"Undo group '{summary['name']}' ended."}

    def _close_undo_group(self, reason: str) -> Dict:
        group, self.undo_group = self.undo_group, None
        if group["actions"]:
            self.undo_stack.append(("group", group["name"], group["actions"]))
            self.redo_stack.clear()
        summary = {
            "name": group["name"],
            "end_reason": reason,
            "command_count": group["command_count"],
            "duration_seconds": round(time.monotonic() - group["opened_at"], 1),
        }
        if reason != "requested":
            self.undo_group_ended_unasked = {
                "summary": summary, "owner": group["owner"], "told": False,
            }
        return summary

    def _caller(self):
        """Who owns what this command begins: its session token, else its socket."""
        session = getattr(self._client, "session", None)
        if session:
            return ("session", session)
        return ("socket", getattr(self._client, "socket", None))

    def _undo(self, params: Dict) -> Dict:
        """Undo operations."""
        self._refuse_inside_undo_group("undo")
        steps = params.get("steps", 1)
        undone = 0

        for _ in range(steps):
            if not self.undo_stack:
                break
            action = self.undo_stack.pop()
            self.redo_stack.append(action)
            undone += 1

        return {
            "undone_steps": undone,
            "requested_steps": steps,
            "message": f"Undid {undone} operation(s)" if undone else "Nothing to undo"
        }

    def _redo(self, params: Dict) -> Dict:
        """Redo operations."""
        self._refuse_inside_undo_group("redo")
        steps = params.get("steps", 1)
        redone = 0

        for _ in range(steps):
            if not self.redo_stack:
                break
            action = self.redo_stack.pop()
            self.undo_stack.append(action)
            redone += 1

        return {
            "redone_steps": redone,
            "requested_steps": steps,
            "message": f"Redid {redone} operation(s)" if redone else "Nothing to redo"
        }

    def _boolean_union(self, params: Dict) -> Dict:
        """Mock boolean union."""
        object_ids = params.get("object_ids", [])
        if len(object_ids) < 2:
            raise Exception("Boolean union requires at least 2 objects")

        if params.get("dry_run"):
            return self._boolean_prediction(
                "Boolean union would create 1 object(s)",
                [[-2, -2, -2], [2, 2, 2]],
                volume=64.0,
                area=96.0,
            )

        result_id = str(uuid.uuid4())
        result = {
            "id": result_id,
            "name": params.get("name", "BooleanUnion"),
            "type": "BREP",
            "layer": self.current_layer,
            "color": {"r": 0, "g": 0, "b": 0},
            "bounding_box": [[-2, -2, -2], [2, 2, 2]],
            "geometry": {}
        }

        if params.get("delete_sources", True):
            for obj_id in object_ids:
                self.objects.pop(obj_id, None)

        self.objects[result_id] = result
        return {"result_ids": [result_id], "count": 1, "message": "Boolean union created 1 object(s)"}

    def _boolean_difference(self, params: Dict) -> Dict:
        """Mock boolean difference."""
        base_id = params.get("base_id")
        subtract_ids = params.get("subtract_ids", [])

        if not base_id or not subtract_ids:
            raise Exception("Boolean difference requires base_id and subtract_ids")

        if params.get("dry_run"):
            return self._boolean_prediction(
                "Boolean difference would create 1 object(s)",
                [[-1, -1, -1], [1, 1, 1]],
                volume=8.0,
                area=24.0,
            )

        result_id = str(uuid.uuid4())
        result = {
            "id": result_id,
            "name": params.get("name", "BooleanDifference"),
            "type": "BREP",
            "layer": self.current_layer,
            "color": {"r": 0, "g": 0, "b": 0},
            "bounding_box": [[-1, -1, -1], [1, 1, 1]],
            "geometry": {}
        }

        if params.get("delete_sources", True):
            self.objects.pop(base_id, None)
            for obj_id in subtract_ids:
                self.objects.pop(obj_id, None)

        self.objects[result_id] = result
        return {"result_ids": [result_id], "count": 1, "message": "Boolean difference created 1 object(s)"}

    def _boolean_intersection(self, params: Dict) -> Dict:
        """Mock boolean intersection."""
        object_ids = params.get("object_ids", [])
        if len(object_ids) < 2:
            raise Exception("Boolean intersection requires at least 2 objects")

        if params.get("dry_run"):
            return self._boolean_prediction(
                "Boolean intersection would create 1 object(s)",
                [[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
                volume=1.0,
                area=6.0,
            )

        result_id = str(uuid.uuid4())
        result = {
            "id": result_id,
            "name": params.get("name", "BooleanIntersection"),
            "type": "BREP",
            "layer": self.current_layer,
            "color": {"r": 0, "g": 0, "b": 0},
            "bounding_box": [[-0.5, -0.5, -0.5], [0.5, 0.5, 0.5]],
            "geometry": {}
        }

        if params.get("delete_sources", True):
            for obj_id in object_ids:
                self.objects.pop(obj_id, None)

        self.objects[result_id] = result
        return {"result_ids": [result_id], "count": 1, "message": "Boolean intersection created 1 object(s)"}

    def _boolean_prediction(self, message: str, bounding_box: list, volume: float, area: float) -> Dict:
        """Mirror the plugin's dry_run response: the metrics a real run would
        produce, with no object added or removed. The mock holds no real
        geometry, so the numbers are fixed to the bounding box the matching
        handler uses; this exercises the prediction wiring and shape."""
        return {
            "dry_run": True,
            "would_succeed": True,
            "count": 1,
            "results": [
                {
                    "valid": True,
                    "is_solid": True,
                    "volume": volume,
                    "area": area,
                    "bounding_box": bounding_box,
                }
            ],
            "message": message,
        }


    def _run_command(self, params: Dict) -> Dict:
        """Mock Rhino command execution. Returns a fake captured output."""
        command = params.get("command", "")
        if not command:
            raise Exception("command is required")
        return {
            "success": True,
            "command": command,
            "output": f"Mock executed: {command}"
        }

    def _execute_script(self, params: Dict) -> Dict:
        """Mock Python script execution. Returns the new {success, output, message} shape."""
        code = params.get("code", "")
        if not code:
            raise Exception("code is required")
        # Mock heuristic: code containing "raise" or "syntax error" simulates a failure.
        lowered = code.lower()
        if "raise" in lowered or "syntax error" in lowered:
            return {
                "success": False,
                "output": "partial output before error\n",
                "message": "ScriptError: simulated failure"
            }
        return {
            "success": True,
            "output": "Mock script ran.\n"
        }

    def _modify_objects(self, params: Dict) -> Dict:
        """Mock batch modify. Mirrors the C# return shape:
        {success_count, failure_count, total, errors}."""
        objects = params.get("objects", [])
        all_flag = bool(params.get("all"))
        success = 0
        failures: list = []

        targets: list
        if all_flag and objects:
            template = objects[0]
            targets = [{**template, "id": obj_id} for obj_id in list(self.objects.keys())]
        else:
            targets = objects

        for item in targets:
            try:
                obj_id = item.get("id")
                if obj_id and obj_id in self.objects:
                    if "new_color" in item:
                        c = item["new_color"]
                        self.objects[obj_id]["color"] = {"r": c[0], "g": c[1], "b": c[2]}
                    if "new_name" in item:
                        self.objects[obj_id]["name"] = item["new_name"]
                    success += 1
                else:
                    failures.append({"id": obj_id, "error": "not found"})
            except Exception as e:
                failures.append({"id": item.get("id"), "error": str(e)})

        return {
            "success_count": success,
            "failure_count": len(failures),
            "total": success + len(failures),
            "errors": failures,
        }

    def _execute_csharp(self, params: Dict) -> Dict:
        """Mock C# execution. Mirrors the {success, output, message} shape used
        by execute_rhinoscript_python_code so wrapper tests can share fixtures."""
        code = params.get("code", "")
        if not code:
            raise Exception("code is required")
        lowered = code.lower()
        if "syntax error" in lowered:
            return {
                "success": False,
                "phase": "compile",
                "line": 1,
                "column": 1,
                "output": "",
                "message": "Compilation failed, so nothing was run:\n  simulated failure",
            }
        if params.get("validate_only"):
            return {
                "success": True,
                "output": "",
                "result": "The script compiles. Nothing was run.",
            }
        if "throw" in lowered:
            result = {
                "success": False,
                "phase": "runtime",
                "line": 1,
                "column": 1,
                "error_type": "Exception",
                "output": "partial output before error\n",
                "message": "Script failed at line 1: Exception: simulated failure",
            }
            if params.get("rollback_on_error"):
                result["rolled_back"] = True
            return result
        return {"success": True, "output": "Mock C# ran.\n"}

    # Precomputed 1x1 images (a transparent PNG and a white JPEG).
    TINY_PNG_B64 = (
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR4nGNgAAIAAAUAAeImBZsAAAAASUVORK5CYII="
    )
    TINY_JPEG_B64 = (
        "/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDABALDA4MChAODQ4SERATGCgaGBYWGDEjJR0oOjM9PDkzODdASFxOQERX"
        "RTc4UG1RV19iZ2hnPk1xeXBkeFxlZ2P/wAALCAABAAEBAREA/8QAFAABAAAAAAAAAAAAAAAAAAAAB//EABQQAQAA"
        "AAAAAAAAAAAAAAAAAAD/2gAIAQEAAD8AQH//2Q=="
    )

    # Rhino 8's built-in display modes, in the order the plugin lists them.
    DISPLAY_MODES = ("Wireframe", "Shaded", "Rendered", "Ghosted", "X-Ray", "Technical",
                     "Artistic", "Pen", "Arctic", "Raytraced")
    # Same sentences as plugin/McpException.cs.
    CAMERA_AND_FRAMING_MESSAGE = (
        "An explicit camera (camera_location, camera_target, lens_length) cannot be "
        "combined with framing (frame_object_ids, frame_bbox, zoom_to_fit)"
    )
    CAMERA_AND_FRAMING_GUIDANCE = (
        "Pass camera_location, camera_target or lens_length to look from a known "
        "point, or frame_object_ids, frame_bbox or zoom_to_fit to frame geometry, "
        "not both."
    )

    def _check_capture_params(self, params: Dict) -> None:
        """The refusals CaptureViewport.cs makes before touching any view."""
        has_camera = any(
            params.get(k) is not None for k in ("camera_location", "camera_target", "lens_length")
        )
        has_frame = bool(params.get("zoom_to_fit")) or any(
            params.get(k) is not None for k in ("frame_object_ids", "frame_bbox")
        )
        if has_camera and has_frame:
            raise MockRhinoError("invalid_argument", self.CAMERA_AND_FRAMING_MESSAGE,
                                 self.CAMERA_AND_FRAMING_GUIDANCE)
        mode = params.get("display_mode")
        if mode is not None:
            match = next((m for m in self.DISPLAY_MODES if m.lower() == mode.lower()), None)
            if match is None:
                raise MockRhinoError(
                    "invalid_argument", f"Display mode '{mode}' not found",
                    "Use one of the available display modes: "
                    + ", ".join(self.DISPLAY_MODES) + ".")
            params["display_mode"] = match
        for object_id in [*(params.get("isolate_object_ids") or []),
                          *(params.get("frame_object_ids") or [])]:
            if object_id not in self.objects:
                raise MockRhinoError("not_found", f"Object not found: {object_id}",
                                     self.OBJECT_NOT_FOUND_GUIDANCE)

    def _capture_viewport(self, params: Dict) -> Dict:
        """Mock viewport capture. Returns a 1x1 PNG or JPEG (by format) so
        callers that decode base64 image_data succeed without dragging in real
        image data, plus the metadata fields CaptureViewport.cs reports."""
        self._check_capture_params(params)
        image_format = params.get("format", "png")
        image_b64 = self.TINY_JPEG_B64 if image_format == "jpeg" else self.TINY_PNG_B64
        target = params.get("viewport", "active")
        name = self.active_viewport if target.lower() == "active" else next(
            (n for n in self.viewports if n.lower() == target.lower()), None)
        if name is None:
            # A standard view the document lacks: the plugin temporarily
            # reprojects the active view, in parallel projection.
            name = target.capitalize()
            viewport = {**self.viewports[self.active_viewport], "projection": "parallel"}
        else:
            viewport = dict(self.viewports[name])
        viewport["name"] = name
        # Temporary view state for this capture only: echoed into the metadata,
        # never written back to self.viewports, as the plugin restores it.
        if params.get("display_mode"):
            viewport["display_mode"] = params["display_mode"]
        for key in ("camera_location", "camera_target"):
            if params.get(key) is not None:
                viewport[key] = params[key]
        frame = params.get("frame_bbox")
        if params.get("frame_object_ids"):
            boxes = [self.objects[i]["bounding_box"] for i in params["frame_object_ids"]]
            frame = {"min": [min(b[0][a] for b in boxes) for a in range(3)],
                     "max": [max(b[1][a] for b in boxes) for a in range(3)]}
        if frame:
            # Look at the middle of the box from the same direction as before.
            center = [(lo + hi) / 2 for lo, hi in zip(frame["min"], frame["max"])]
            offset = [loc - tgt for loc, tgt in
                      zip(viewport["camera_location"], viewport["camera_target"])]
            viewport["camera_target"] = center
            viewport["camera_location"] = [c + o for c, o in zip(center, offset)]
        isolated = params.get("isolate_object_ids")
        visible = sum(1 for i, o in self.objects.items()
                      if o.get("visible", True) and (isolated is None or i in isolated))
        return {
            "image_data": image_b64,
            "mime_type": f"image/{image_format}",
            "viewport_name": viewport["name"],
            "viewport_target": target,
            "width": params.get("width", 800),
            "height": params.get("height", 600),
            "show_grid": params.get("show_grid", True),
            "show_axes": params.get("show_axes", True),
            "show_cplane_axes": params.get("show_cplane_axes", False),
            "object_count": len(self.objects),
            "display_mode": viewport["display_mode"],
            "projection": viewport["projection"],
            "camera_location": viewport["camera_location"],
            "camera_target": viewport["camera_target"],
            "camera_up": list(viewport["camera_up"]),
            "lens_length": params.get("lens_length", viewport["lens_length"]),
            "scene_bounding_box": self._scene_bounding_box(),
            "visible_object_count": visible,
            "total_object_count": len(self.objects),
        }

    def _make_result_object(self, name: str, type_name: str = "BREP") -> str:
        """Helper: register a placeholder result object and return its id."""
        rid = str(uuid.uuid4())
        self.objects[rid] = {
            "id": rid,
            "name": name,
            "type": type_name,
            "layer": self.current_layer,
            "color": {"r": 0, "g": 0, "b": 0},
            "bounding_box": [[0, 0, 0], [1, 1, 1]],
            "geometry": {},
        }
        return rid

    def _loft(self, params: Dict) -> Dict:
        curves = params.get("curve_ids", [])
        if len(curves) < 2:
            raise Exception("Loft requires at least 2 curves")
        rid = self._make_result_object(params.get("name") or "Loft", "SURFACE")
        return {"result_ids": [rid], "count": 1, "message": "Loft created 1 object(s)"}

    def _extrude_curve(self, params: Dict) -> Dict:
        if not params.get("curve_id"):
            raise Exception("curve_id is required")
        direction = params.get("direction")
        if not (isinstance(direction, list) and len(direction) == 3):
            raise Exception("direction must be [x, y, z]")
        rid = self._make_result_object(params.get("name") or "Extrusion", "EXTRUSION")
        return {"result_id": rid, "message": "Extrusion created"}

    def _sweep1(self, params: Dict) -> Dict:
        if not params.get("rail_id"):
            raise Exception("rail_id is required")
        profiles = params.get("profile_ids", [])
        if not profiles:
            raise Exception("at least one profile_id required")
        rid = self._make_result_object(params.get("name") or "Sweep", "SURFACE")
        return {"result_ids": [rid], "count": 1, "message": "Sweep created 1 object(s)"}

    def _offset_curve(self, params: Dict) -> Dict:
        if not params.get("curve_id"):
            raise Exception("curve_id is required")
        rid = self._make_result_object(params.get("name") or "Offset", "CURVE")
        return {"result_ids": [rid], "count": 1, "message": "Offset created 1 object(s)"}

    def _pipe(self, params: Dict) -> Dict:
        if not params.get("curve_id"):
            raise Exception("curve_id is required")
        radius = params.get("radius")
        if not isinstance(radius, (int, float)) or radius <= 0:
            raise Exception("radius must be a positive number")
        rid = self._make_result_object(params.get("name") or "Pipe", "BREP")
        return {"result_ids": [rid], "count": 1, "message": "Pipe created 1 object(s)"}

    _CURVE_TYPES = {"LINE", "POLYLINE", "CIRCLE", "ARC", "ELLIPSE", "CURVE"}
    _NOT_CUTTABLE_TYPES = _CURVE_TYPES | {"POINT", "POINTS", "MESH", "TEXT", "TEXTDOT"}
    ARRAY_LINEAR_MAX_COPIES = 1000
    CONTOUR_CURVES_MAX_PLANES = 200

    @staticmethod
    def _vector(params: Dict, name: str, command: str) -> list:
        value = params.get(name)
        if not (
            isinstance(value, list)
            and len(value) == 3
            and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value)
        ):
            raise MockRhinoError(
                "invalid_argument",
                f"{command} {name} must be [x, y, z] with three finite numbers",
                f"Pass {name} as three numbers in world coordinates, for example [0, 0, 1].",
            )
        return [float(v) for v in value]

    def _source_objects(self, params: Dict, command: str) -> list:
        """ArrayLinear.cs and ContourCurves.cs resolve every id before they
        build anything, so one bad id refuses the whole call."""
        ids = params.get("object_ids")
        if not isinstance(ids, list) or not ids:
            raise MockRhinoError(
                "invalid_argument",
                f"{command} object_ids must list at least one object id",
                "Pass ids exactly as get_objects returns them.",
            )
        seen = set()
        for oid in ids:
            if oid in seen:
                raise MockRhinoError(
                    "invalid_argument",
                    f"{command} object_ids lists {oid} more than once",
                    "List each object id once.",
                )
            seen.add(oid)
            if oid not in self.objects:
                raise MockRhinoError(
                    "not_found", f"Object not found: {oid}", self.OBJECT_NOT_FOUND_GUIDANCE
                )
        return [self.objects[oid] for oid in ids]

    def _extrude_profile(self, params: Dict) -> Dict:
        """Bookkeeping stand-in for ExtrudeProfile.cs. The mock has no curves to
        check, so loop validity and the in-plane direction check are covered by
        the in-Rhino test; the volume is the length times a unit profile area."""
        direction = self._vector(params, "direction", "extrude_profile")
        length = params.get("length")
        if not isinstance(length, (int, float)) or isinstance(length, bool) or length <= 0:
            raise MockRhinoError(
                "invalid_argument",
                f"extrude_profile length must be positive, got {length}",
                "Pass a length greater than zero in model units; reverse direction "
                "to extrude the other way.",
            )
        norm = sum(v * v for v in direction) ** 0.5
        if norm == 0:
            raise MockRhinoError(
                "invalid_argument",
                "extrude_profile direction must not be a zero vector",
                "Pass a direction that leaves the profile plane, for example the "
                "plane normal.",
            )
        outer = params.get("outer_curve_id")
        inner = params.get("inner_curve_ids") or []
        if len({outer, *inner}) != len(inner) + 1:
            raise Exception("Outer and inner curve IDs must all be distinct")
        for index, oid in enumerate([outer, *inner]):
            role = "outer" if index == 0 else f"inner {index}"
            if oid not in self.objects:
                raise Exception(f"{role} curve object {oid} was not found")
            if self.objects[oid].get("type") not in self._CURVE_TYPES:
                raise Exception(f"Object {oid} is not a curve")

        rid = self._make_result_object(params.get("name") or "", "BREP")
        self._push_undo(("extrude_profile", [rid]))
        return {
            "id": rid,
            "is_solid": True,
            "face_count": 3 + len(inner),
            "inner_loop_count": len(inner),
            "extrusion_vector": [v / norm * length for v in direction],
            "volume": float(length),
            "message": f"Extruded one closed solid with {len(inner)} through-opening(s)",
        }

    def _array_linear(self, params: Dict) -> Dict:
        """Copies at k × step for k = 1..count − 1, every attribute kept, as one
        undo step. Mirrors ArrayLinear.cs's refusals and its row order."""
        step = self._vector(params, "step", "array_linear")
        if not any(step):
            raise MockRhinoError(
                "invalid_argument",
                "array_linear step must not be a zero vector",
                "Pass the offset between neighbouring instances in world "
                "coordinates, for example [600, 0, 0].",
            )
        count = params.get("count")
        if isinstance(count, bool) or not isinstance(count, int) or count < 2:
            raise MockRhinoError(
                "invalid_argument",
                f"array_linear count must be at least 2, got {count}",
                "count is the total number of instances including the originals; "
                "2 makes one copy of each object.",
            )
        ids = params.get("object_ids")
        limit = self.ARRAY_LINEAR_MAX_COPIES
        if isinstance(ids, list) and len(ids) * (count - 1) > limit:
            raise MockRhinoError(
                "invalid_argument",
                f"array_linear would make {len(ids) * (count - 1)} copies "
                f"({len(ids)} object(s) × {count - 1} step(s)); the limit is "
                f"{limit} per call",
                "Lower count or pass fewer object_ids so that objects × "
                f"(count − 1) is at most {limit}.",
            )
        sources = self._source_objects(params, "array_linear")

        copies = []
        for source in sources:
            for k in range(1, count):
                offset = [k * v for v in step]
                copy = json.loads(json.dumps(source))
                copy["id"] = str(uuid.uuid4())
                box = source.get("bounding_box")
                if box:
                    copy["bounding_box"] = [
                        [c + o for c, o in zip(corner, offset)] for corner in box
                    ]
                self.objects[copy["id"]] = copy
                copies.append(
                    {
                        "source_id": source["id"],
                        "step_index": k,
                        "offset": offset,
                        "id": copy["id"],
                    }
                )
        self._push_undo(("array_linear", [c["id"] for c in copies]))
        return {
            "copy_count": len(copies),
            "step": step,
            "count": count,
            "copies": copies,
            "message": f"Made {len(copies)} copies of {len(sources)} object(s) "
            f"across {count - 1} step(s)",
        }

    def _contour_curves(self, params: Dict) -> Dict:
        """Stand-in for ContourCurves.cs over the objects' bounding boxes: a
        plane that crosses a source's box gives one curve (open for a SURFACE,
        closed for anything else), a plane that misses it gives none. Real cuts
        are covered by the in-Rhino test."""
        origin = self._vector(params, "origin", "contour_curves")
        normal = self._vector(params, "normal", "contour_curves")
        norm = sum(v * v for v in normal) ** 0.5
        if norm == 0:
            raise MockRhinoError(
                "invalid_argument",
                "contour_curves normal must not be a zero vector",
                "Pass the direction the planes are stacked along, for example "
                "[0, 0, 1] for horizontal cuts.",
            )
        unit = [v / norm for v in normal]
        spacing = params.get("spacing")
        if not isinstance(spacing, (int, float)) or isinstance(spacing, bool) or spacing <= 0:
            raise MockRhinoError(
                "invalid_argument",
                f"contour_curves spacing must be positive, got {spacing}",
                "Pass the distance between neighbouring planes in model units; "
                "reverse normal to stack the other way.",
            )
        count = params.get("count")
        limit = self.CONTOUR_CURVES_MAX_PLANES
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= limit:
            raise MockRhinoError(
                "invalid_argument",
                f"contour_curves count must be between 1 and {limit}, got {count}",
                "count is the number of planes; split a taller stack into calls "
                f"of at most {limit} planes.",
            )
        sources = self._source_objects(params, "contour_curves")
        for source in sources:
            if source.get("type") in self._NOT_CUTTABLE_TYPES:
                raise MockRhinoError(
                    "invalid_argument",
                    f"contour_curves cannot cut object {source['id']}: it is not a "
                    "surface, polysurface or extrusion",
                    "Pass surfaces, polysurfaces or extrusions; use get_objects to "
                    "check each object's type.",
                )

        def along(point):
            return sum((p - o) * u for p, o, u in zip(point, origin, unit))

        contours = []
        added = []
        for source in sources:
            low_corner, high_corner = source.get("bounding_box") or [[0, 0, 0], [0, 0, 0]]
            corners = [
                [x, y, z]
                for x in (low_corner[0], high_corner[0])
                for y in (low_corner[1], high_corner[1])
                for z in (low_corner[2], high_corner[2])
            ]
            low = min(along(c) for c in corners)
            high = max(along(c) for c in corners)
            is_open = source.get("type") == "SURFACE"
            planes = []
            for index in range(count):
                offset = index * spacing
                curve_ids = []
                if low <= offset <= high:
                    cid = self._make_result_object("", "CURVE")
                    self.objects[cid]["layer"] = source.get("layer", self.current_layer)
                    curve_ids.append(cid)
                    added.append(cid)
                planes.append(
                    {
                        "index": index,
                        "offset": offset,
                        "curve_ids": curve_ids,
                        "closed_count": 0 if is_open else len(curve_ids),
                        "open_count": len(curve_ids) if is_open else 0,
                    }
                )
            contours.append({"source_id": source["id"], "planes": planes})
        self._push_undo(("contour_curves", added))
        return {
            "normal": unit,
            "spacing": spacing,
            "count": count,
            "curve_count": len(added),
            "contours": contours,
            "message": f"Added {len(added)} contour curve(s) from {len(sources)} "
            f"object(s) at {count} plane(s)",
        }

    def _get_commands(self, params: Dict) -> Dict:
        """Mock listing of Rhino command names."""
        all_commands = ["Box", "Circle", "Sphere", "BooleanUnion", "BooleanDifference", "Line"]
        filter_str = (params.get("filter") or "").lower()
        if filter_str:
            matched = [c for c in all_commands if filter_str in c.lower()]
        else:
            matched = list(all_commands)
        matched.sort(key=str.lower)
        return {"count": len(matched), "commands": matched}

    def _describe_capabilities(self, params: Dict) -> Dict:
        """Self-description built from the mock's own handler table, the way the
        real plugin builds it from its live dispatch table. In legacy_plugin mode
        supports_dry_run is left out of every entry, which is all an old plugin's
        answer can say."""
        commands = []
        for name in sorted(self._handlers()):
            entry = {"name": name, "read_only": name not in self._MUTATING_COMMANDS}
            if not self.legacy_plugin:
                entry["supports_dry_run"] = name in self.SUPPORTS_DRY_RUN
            commands.append(entry)

        return {
            "version": self.plugin_version,
            "command_count": len(commands),
            "commands": commands,
            "perception": {
                "description": "Mutating commands accept opt-in envelope flags.",
                "envelope_flags": [
                    {"flag": "include_delta", "attaches": "_delta",
                     "description": "Attaches a change-delta to a mutating command's result."},
                    {"flag": "include_health", "attaches": "_health",
                     "description": "Attaches a geometry-health report to a mutating command's result."},
                ],
            },
        }


if __name__ == "__main__":
    server = MockRhinoServer()
    server.start()

    print("\nMock Rhino server running. Press Ctrl+C to stop.\n")
    try:
        while True:
            import time
            time.sleep(1)
    except KeyboardInterrupt:
        server.stop()
