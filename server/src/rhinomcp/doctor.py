"""`rhinomcp doctor`: a setup preflight that runs without an MCP client.

It checks the two things a failing MCP chat cannot report on itself: the
launch command the client is configured with, and the Rhino bridge the server
would connect to. It inspects and reads only. It never runs the launch
command and sends Rhino nothing but two read-only commands.
"""

import argparse
import json
import os
import shutil
import socket
from dataclasses import asdict, dataclass

from rhinomcp import server

# Diagnostic codes. They are part of the --json output, so keep them stable.
LAUNCH_OK = "launch_ok"
LAUNCH_EXECUTABLE_NOT_FOUND = "launch_executable_not_found"
LAUNCH_DIRECTORY_NOT_FOUND = "launch_directory_not_found"
BRIDGE_OK = "bridge_ok"
BRIDGE_UNREACHABLE = "bridge_unreachable"
BRIDGE_NOT_RHINOMCP = "bridge_not_rhinomcp"
VERSIONS_MATCH = "versions_match"
VERSION_SKEW = "version_skew"
VERSION_UNKNOWN = "version_unknown"
DOCUMENT_OK = "document_ok"
DOCUMENT_UNAVAILABLE = "document_unavailable"

DEFAULT_TIMEOUT = 3.0
DIRECTORY_OPTIONS = ("--directory", "--project")


@dataclass(frozen=True)
class Check:
    name: str  # "launch" | "bridge" | "versions" | "document"
    status: str  # "ok" | "warn" | "fail"
    code: str
    message: str
    remediation: str | None
    details: dict


@dataclass(frozen=True)
class Probe:
    """What one bounded conversation with the endpoint found."""

    code: str
    reason: str | None = None
    capabilities: dict | None = None
    context: dict | None = None


def _exchange(sock: socket.socket, command_type: str) -> dict:
    """Send one framed command and read one framed reply envelope.

    Raises OSError when the socket fails or times out, ValueError when the
    reply is not a RhinoMCP envelope.
    """
    body = json.dumps({"type": command_type, "params": {}}).encode("utf-8")
    sock.sendall(len(body).to_bytes(server.FRAME_HEADER_SIZE, "big") + body)

    length = int.from_bytes(_read_exact(sock, server.FRAME_HEADER_SIZE), "big")
    if length <= 0 or length > server.MAX_FRAME_SIZE:
        raise ValueError(f"reply frame length {length} is out of range")
    reply = json.loads(_read_exact(sock, length).decode("utf-8"))
    if not isinstance(reply, dict) or "status" not in reply:
        raise ValueError("reply is not a JSON object with a status")
    return reply


def _read_exact(sock: socket.socket, count: int) -> bytes:
    data = bytearray()
    while len(data) < count:
        chunk = sock.recv(min(count - len(data), 65536))
        if not chunk:
            raise ConnectionError("peer closed the connection before replying")
        data.extend(chunk)
    return bytes(data)


def _describe(error: Exception) -> str:
    if isinstance(error, TimeoutError):
        return "timed out"
    return str(error) or type(error).__name__


def probe(host: str, port: int, timeout: float) -> Probe:
    """Classify the endpoint. Every socket and framing error ends here."""
    try:
        sock = socket.create_connection((host, port), timeout)
    except OSError as error:
        return Probe(BRIDGE_UNREACHABLE, reason=_describe(error))
    with sock:
        sock.settimeout(timeout)
        try:
            capabilities = _exchange(sock, "describe_capabilities")
        except (OSError, ValueError) as error:
            return Probe(BRIDGE_NOT_RHINOMCP, reason=_describe(error))
        try:
            context = _exchange(sock, "get_context")
        except (OSError, ValueError) as error:
            return Probe(BRIDGE_OK, reason=_describe(error), capabilities=capabilities)
        return Probe(BRIDGE_OK, capabilities=capabilities, context=context)


def _directory_arguments(arguments: list[str]) -> list[tuple[str, str]]:
    """(option, path) for each --directory / --project, in either form."""
    found = []
    for index, argument in enumerate(arguments):
        option, equals, value = argument.partition("=")
        if option not in DIRECTORY_OPTIONS:
            continue
        if equals:
            found.append((option, value))
        elif index + 1 < len(arguments):
            found.append((option, arguments[index + 1]))
    return found


def check_launch(launch: list[str]) -> Check:
    executable, arguments = launch[0], launch[1:]
    details: dict = {"executable": executable, "resolved_executable": None}

    # which() also covers a path with a separator: it returns it only when it
    # is an existing executable file.
    resolved = shutil.which(executable)
    if resolved is None:
        has_path = os.sep in executable or bool(os.altsep and os.altsep in executable)
        where = "is not an executable file" if has_path else "is not on PATH"
        return Check(
            "launch",
            "fail",
            LAUNCH_EXECUTABLE_NOT_FOUND,
            f"launch executable {executable!r} {where}",
            f"Fix the command in the MCP client config, or install {executable!r} "
            "where the client can find it.",
            details,
        )
    details["resolved_executable"] = resolved

    directories = _directory_arguments(arguments)
    details["directories"] = [path for _, path in directories]
    for option, path in directories:
        if not os.path.isdir(path):
            details["missing_directory"] = path
            return Check(
                "launch",
                "fail",
                LAUNCH_DIRECTORY_NOT_FOUND,
                f"{option} {path!r} is not an existing directory",
                "The MCP client config points at a moved or deleted checkout. "
                f"Update the {option} path in the client config.",
                details,
            )

    message = f"{executable} resolves to {resolved}"
    if directories:
        message += "; " + ", ".join(
            f"{option} {path} exists" for option, path in directories
        )
    return Check("launch", "ok", LAUNCH_OK, message, None, details)


def check_bridge(found: Probe, host: str, port: int) -> Check:
    details = {"host": host, "port": port, "reason": found.reason}
    if found.code == BRIDGE_UNREACHABLE:
        return Check(
            "bridge",
            "fail",
            BRIDGE_UNREACHABLE,
            f"nothing answers at {host}:{port} ({found.reason})",
            "Open a Rhino document and run `mcpstart`. Then run `mcpstatus` in "
            f"Rhino and confirm it reports port {port}. If it reports another "
            "port, set RHINO_MCP_PORT to that port in the MCP client config.",
            details,
        )
    if found.code == BRIDGE_NOT_RHINOMCP:
        return Check(
            "bridge",
            "fail",
            BRIDGE_NOT_RHINOMCP,
            f"{host}:{port} accepts connections but does not speak RhinoMCP "
            f"({found.reason})",
            f"Another program owns port {port}. Run `mcpstatus` in Rhino to see "
            "the port Rhino really listens on, and set RHINO_MCP_PORT to it.",
            details,
        )
    del details["reason"]
    return Check(
        "bridge",
        "ok",
        BRIDGE_OK,
        f"RhinoMCP bridge answers at {host}:{port}",
        None,
        details,
    )


def _result(reply: dict | None) -> dict:
    """The payload of a successful reply envelope, else an empty dict."""
    if (
        reply
        and reply.get("status") == "success"
        and isinstance(reply.get("result"), dict)
    ):
        return reply["result"]
    return {}


def check_versions(found: Probe) -> Check:
    plugin_version = _result(found.capabilities).get("version")
    report = server.version_skew_report(plugin_version)
    details = {
        "server_version": report["server_version"],
        "plugin_version": plugin_version,
    }
    versions = f"server {report['server_version']}, plugin {plugin_version}"
    if report["plugin_matches_server"] is None:
        return Check(
            "versions",
            "warn",
            VERSION_UNKNOWN,
            f"cannot compare versions ({versions})",
            None if plugin_version else server.PLUGIN_UPDATE_ADVICE,
            details,
        )
    if not report["plugin_matches_server"]:
        return Check(
            "versions", "warn", VERSION_SKEW, versions, report["update_advice"], details
        )
    return Check("versions", "ok", VERSIONS_MATCH, versions, None, details)


def check_document(found: Probe) -> Check:
    context = _result(found.context)
    if context:
        name = context.get("document_name") or None
        count = context.get("object_count")
        details = {
            "document_name": name,
            "document_path": context.get("document_path") or None,
            "object_count": count,
            "units": context.get("units"),
        }
        message = f"{name or 'untitled document'}, {count} objects"
        return Check("document", "ok", DOCUMENT_OK, message, None, details)

    commands = _result(found.capabilities).get("commands")
    listed = isinstance(commands, list) and any(
        isinstance(entry, dict) and entry.get("name") == "get_context"
        for entry in commands
    )
    reason = found.reason or (found.context or {}).get("message") or "no answer"
    details = {"reason": reason}
    if not listed:
        return Check(
            "document",
            "warn",
            DOCUMENT_UNAVAILABLE,
            "the plugin does not offer get_context, so the document cannot be read",
            server.PLUGIN_UPDATE_ADVICE,
            details,
        )
    return Check(
        "document",
        "fail",
        DOCUMENT_UNAVAILABLE,
        f"get_context failed: {reason}",
        "Make sure a document is open in the Rhino that owns this port, then "
        "run doctor again.",
        details,
    )


def run_checks(
    host: str, port: int, timeout: float, launch: list[str] | None
) -> list[Check]:
    checks = [check_launch(launch)] if launch else []
    found = probe(host, port, timeout)
    checks.append(check_bridge(found, host, port))
    if found.code == BRIDGE_OK:
        checks.append(check_versions(found))
        checks.append(check_document(found))
    return checks


def _positive_seconds(text: str) -> float:
    value = float(text)
    if value <= 0:
        raise argparse.ArgumentTypeError("must be greater than 0")
    return value


def _parse(argv: list[str]) -> tuple[argparse.Namespace, list[str] | None]:
    # Split at the first "--" by hand so the launch command's own options
    # never reach argparse.
    own, launch = argv, None
    if "--" in argv:
        split = argv.index("--")
        own, launch = argv[:split], argv[split + 1 :]
    parser = argparse.ArgumentParser(
        prog="rhinomcp doctor",
        usage="%(prog)s [-h] [--json] [--timeout SECONDS] [-- LAUNCH_EXECUTABLE [ARGS...]]",
        description="Check the MCP client's launch command and the Rhino bridge. "
        "The Rhino endpoint comes from RHINO_MCP_HOST and RHINO_MCP_PORT.",
        epilog="Everything after -- is the launch command from the MCP client "
        "config. It is inspected, never executed.",
    )
    parser.add_argument("--json", action="store_true", help="print one JSON object")
    parser.add_argument(
        "--timeout",
        type=_positive_seconds,
        default=DEFAULT_TIMEOUT,
        metavar="SECONDS",
        help=f"limit for the connect and for each read (default {DEFAULT_TIMEOUT})",
    )
    return parser.parse_args(own), launch


def _render(checks: list[Check], host: str, port: int) -> str:
    lines = [
        f"RhinoMCP doctor, server {server.server_version() or 'unknown'}, "
        f"endpoint {host}:{port} (RHINO_MCP_HOST:RHINO_MCP_PORT)"
    ]
    for check in checks:
        lines.append(f"[{check.status}] {check.name}: {check.message}")
        if check.remediation:
            lines.append(f"  fix: {check.remediation}")
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    options, launch = _parse(argv)
    host, port = server.RHINO_HOST, server.RHINO_PORT
    checks = run_checks(host, port, options.timeout, launch)
    ok = all(check.status != "fail" for check in checks)
    if options.json:
        print(
            json.dumps(
                {
                    "ok": ok,
                    "server_version": server.server_version(),
                    "endpoint": {"host": host, "port": port},
                    "checks": [asdict(check) for check in checks],
                },
                indent=2,
            )
        )
    else:
        print(_render(checks, host, port))
    return 0 if ok else 1
