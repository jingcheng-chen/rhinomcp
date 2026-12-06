"""Behavior tests for `rhinomcp doctor`, driven through its command line."""

import json
import socket
import sys
import threading
import time

import pytest

import rhinomcp.server as srv
from rhinomcp import doctor
from tests.mock_rhino_server import MockRhinoServer

TIMEOUT = "0.5"


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture
def endpoint(monkeypatch):
    """Point the server's configured endpoint at a port nothing listens on."""
    port = _free_port()
    monkeypatch.setattr(srv, "RHINO_HOST", "127.0.0.1")
    monkeypatch.setattr(srv, "RHINO_PORT", port)
    return port


@pytest.fixture(scope="module")
def shared_bridge():
    # One mock for the module: stopping it waits out its accept timeout.
    server = MockRhinoServer(port=_free_port())
    server.start()
    yield server
    server.stop()


@pytest.fixture
def bridge(shared_bridge, monkeypatch):
    """A simulated RhinoMCP bridge at the configured endpoint: same version
    as this server, an empty document named mock.3dm."""
    monkeypatch.setattr(srv, "RHINO_HOST", "127.0.0.1")
    monkeypatch.setattr(srv, "RHINO_PORT", shared_bridge.port)
    use_plugin_version(shared_bridge, srv.server_version())
    shared_bridge.document_name = "mock.3dm"
    shared_bridge.objects = {}
    shared_bridge.received_commands = []
    return shared_bridge


def use_plugin_version(bridge, version):
    bridge.plugin_version = version
    bridge._handler_table = None


@pytest.fixture
def listener(endpoint):
    """A TCP service that is not RhinoMCP. It accepts, sends `listener.reply`
    if set, and keeps the connection open."""
    sock = socket.socket()
    sock.bind(("127.0.0.1", endpoint))
    sock.listen(1)
    sock.settimeout(5.0)
    accepted = []

    def serve():
        try:
            client, _ = sock.accept()
        except OSError:
            return
        accepted.append(client)
        if serve.reply:
            client.sendall(serve.reply)

    serve.reply = b""
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield serve
    sock.close()
    thread.join(timeout=2.0)
    for client in accepted:
        client.close()


def run_json(capsys, *args):
    capsys.readouterr()
    status = doctor.main(["--json", "--timeout", TIMEOUT, *args])
    report = json.loads(capsys.readouterr().out)
    return status, report, {check["name"]: check for check in report["checks"]}


class TestLaunchCommand:
    def test_executable_missing_from_path(self, endpoint, capsys):
        status, report, checks = run_json(capsys, "--", "no-such-launcher-xyz", "run")

        assert status == 1
        assert report["checks"][0]["name"] == "launch"
        launch = checks["launch"]
        assert launch["status"] == "fail"
        assert launch["code"] == "launch_executable_not_found"
        assert "no-such-launcher-xyz" in launch["message"]
        assert "client config" in launch["remediation"]

    def test_executable_path_that_does_not_exist(self, endpoint, capsys, tmp_path):
        missing = str(tmp_path / "bin" / "uv")

        _, _, checks = run_json(capsys, "--", missing, "run", "rhinomcp")

        assert checks["launch"]["code"] == "launch_executable_not_found"
        assert missing in checks["launch"]["message"]

    @pytest.mark.parametrize("form", ["separate", "equals"])
    @pytest.mark.parametrize("option", ["--directory", "--project"])
    def test_stale_directory(self, endpoint, capsys, tmp_path, option, form):
        stale = str(tmp_path / "old-checkout" / "server")
        directory = [option, stale] if form == "separate" else [f"{option}={stale}"]

        status, _, checks = run_json(
            capsys, "--", sys.executable, *directory, "run", "rhinomcp"
        )

        assert status == 1
        launch = checks["launch"]
        assert launch["code"] == "launch_directory_not_found"
        assert stale in launch["message"]
        assert launch["details"]["missing_directory"] == stale
        assert "moved or deleted" in launch["remediation"]

    def test_missing_executable_is_reported_before_a_stale_directory(
        self, endpoint, capsys, tmp_path
    ):
        _, _, checks = run_json(
            capsys, "--", "no-such-launcher-xyz", "--directory", str(tmp_path / "gone")
        )

        assert checks["launch"]["code"] == "launch_executable_not_found"

    def test_valid_launch_command(self, endpoint, capsys, tmp_path):
        _, _, checks = run_json(
            capsys, "--", sys.executable, "--directory", str(tmp_path), "run", "rhinomcp"
        )

        launch = checks["launch"]
        assert (launch["status"], launch["code"]) == ("ok", "launch_ok")
        assert launch["details"]["resolved_executable"] == sys.executable

    def test_launch_command_is_not_executed(self, endpoint, capsys, tmp_path):
        marker = tmp_path / "ran"

        run_json(
            capsys, "--", sys.executable, "-c", f"open({str(marker)!r}, 'w').close()"
        )

        assert not marker.exists()

    def test_no_launch_check_without_a_launch_command(self, endpoint, capsys):
        _, _, checks = run_json(capsys)

        assert "launch" not in checks


class TestBridge:
    def test_closed_port_is_unreachable(self, endpoint, capsys):
        status, report, checks = run_json(capsys)

        assert status == 1
        assert report["ok"] is False
        assert checks["bridge"]["status"] == "fail"
        assert checks["bridge"]["code"] == "bridge_unreachable"
        assert f"127.0.0.1:{endpoint}" in checks["bridge"]["message"]
        assert set(checks) == {"bridge"}

    def test_stopped_bridge_guidance_in_human_output(self, endpoint, capsys):
        status = doctor.main(["--timeout", TIMEOUT])
        out = capsys.readouterr().out

        assert status == 1
        assert "RhinoMCP doctor" in out
        assert f"127.0.0.1:{endpoint}" in out
        assert "[fail] bridge:" in out
        assert "  fix: " in out
        assert "Open a Rhino document" in out
        assert "`mcpstart`" in out
        assert "`mcpstatus`" in out
        assert "RHINO_MCP_PORT" in out

    def test_silent_listener_is_not_rhinomcp(self, listener, capsys):
        started = time.monotonic()
        status, _, checks = run_json(capsys)
        elapsed = time.monotonic() - started

        assert status == 1
        assert checks["bridge"]["code"] == "bridge_not_rhinomcp"
        assert "mcpstatus" in checks["bridge"]["remediation"]
        assert set(checks) == {"bridge"}
        assert elapsed < 3.0

    @pytest.mark.parametrize(
        "reply",
        [
            b"HTTP/1.1 400 Bad Request\r\n\r\n",
            (9).to_bytes(4, "big") + b"not json!",
            (2).to_bytes(4, "big") + b"[]",
        ],
        ids=["bad-frame-length", "not-json", "not-an-envelope"],
    )
    def test_garbage_reply_is_not_rhinomcp(self, listener, capsys, reply):
        listener.reply = reply

        status, _, checks = run_json(capsys)

        assert status == 1
        assert checks["bridge"]["code"] == "bridge_not_rhinomcp"


class TestHealthyBridge:
    def test_reports_endpoint_versions_and_document(self, bridge, capsys):
        endpoint = bridge.port
        create = bridge._handlers()["create_object"]
        for _ in range(12):
            create({"type": "BOX", "params": {"width": 1, "length": 1, "height": 1}})

        status, report, checks = run_json(capsys)

        assert status == 0
        assert report["ok"] is True
        assert report["endpoint"] == {"host": "127.0.0.1", "port": endpoint}
        assert report["server_version"] == srv.server_version()
        assert [check["name"] for check in report["checks"]] == [
            "bridge",
            "versions",
            "document",
        ]
        assert checks["bridge"]["code"] == "bridge_ok"
        assert checks["versions"]["code"] == "versions_match"
        assert checks["versions"]["details"] == {
            "server_version": srv.server_version(),
            "plugin_version": srv.server_version(),
        }
        document = checks["document"]
        assert document["code"] == "document_ok"
        assert document["message"] == "mock.3dm, 12 objects"
        assert document["details"] == {
            "document_name": "mock.3dm",
            "document_path": "/mock/mock.3dm",
            "object_count": 12,
            "units": "Millimeters",
        }

    def test_sends_only_the_two_read_only_commands(self, bridge, capsys):
        run_json(capsys)

        assert bridge.received_commands == ["describe_capabilities", "get_context"]

    def test_untitled_empty_document_is_explicit(self, bridge, capsys):
        bridge.document_name = None

        status, _, checks = run_json(capsys)

        assert status == 0
        document = checks["document"]
        assert document["code"] == "document_ok"
        assert document["message"] == "untitled document, 0 objects"
        assert document["details"]["document_name"] is None
        assert document["details"]["document_path"] is None
        assert document["details"]["object_count"] == 0

    def test_human_output(self, bridge, capsys):
        endpoint = bridge.port
        capsys.readouterr()
        status = doctor.main(["--timeout", TIMEOUT])
        out = capsys.readouterr().out

        assert status == 0
        header = out.splitlines()[0]
        assert "RhinoMCP doctor" in header
        assert srv.server_version() in header
        assert f"127.0.0.1:{endpoint}" in header
        assert "RHINO_MCP_PORT" in header
        assert f"[ok] bridge: RhinoMCP bridge answers at 127.0.0.1:{endpoint}" in out
        assert "[ok] document: mock.3dm, 0 objects" in out

    def test_version_skew_warns_without_failing(self, bridge, capsys):
        use_plugin_version(bridge, "0.5.0")

        status, report, checks = run_json(capsys)

        assert status == 0
        assert report["ok"] is True
        versions = checks["versions"]
        assert (versions["status"], versions["code"]) == ("warn", "version_skew")
        assert versions["details"]["plugin_version"] == "0.5.0"
        assert "Package Manager" in versions["remediation"]

    def test_plugin_without_get_context_warns(self, bridge, capsys):
        use_plugin_version(bridge, "0.4.1")

        status, _, checks = run_json(capsys)

        assert status == 0
        assert checks["bridge"]["code"] == "bridge_ok"
        document = checks["document"]
        assert (document["status"], document["code"]) == ("warn", "document_unavailable")
        assert document["remediation"]

    def test_get_context_error_fails(self, bridge, capsys):
        def no_document(params):
            raise RuntimeError("No active document")

        bridge._handlers()["get_context"] = no_document  # reset by the next bridge fixture

        status, _, checks = run_json(capsys)

        assert status == 1
        document = checks["document"]
        assert (document["status"], document["code"]) == ("fail", "document_unavailable")
        assert "No active document" in document["message"]


class TestEntryPoint:
    def test_server_main_dispatches_to_doctor(self, endpoint, capsys, monkeypatch):
        monkeypatch.setattr(sys, "argv", ["rhinomcp", "doctor", "--json", "--timeout", TIMEOUT])
        monkeypatch.setattr(srv.mcp, "run", lambda *a, **k: pytest.fail("server started"))

        with pytest.raises(SystemExit) as exit_info:
            srv.main()

        assert exit_info.value.code == 1
        report = json.loads(capsys.readouterr().out)
        assert report["checks"][0]["code"] == "bridge_unreachable"

    def test_server_main_without_doctor_runs_the_server(self, monkeypatch):
        started = []
        monkeypatch.setattr(sys, "argv", ["rhinomcp"])
        monkeypatch.setattr(srv.mcp, "run", lambda: started.append(True))

        srv.main()

        assert started == [True]
