"""extrude_profile, array_linear and contour_curves (#110): what each tool
sends, what it refuses without a round trip, and what comes back through the
mock plugin over a real socket."""

import time
from unittest.mock import MagicMock

import pytest

from tests.mock_rhino_server import MockRhinoServer

OUTER = "00000000-0000-0000-0000-000000000001"
HOLE_A = "00000000-0000-0000-0000-000000000002"
HOLE_B = "00000000-0000-0000-0000-000000000003"
MISSING = "00000000-0000-0000-0000-00000000dead"


@pytest.fixture
def sent(monkeypatch):
    """The three tools wired to a recording connection; nothing is sent."""
    import rhinomcp.tools.array_linear as array_mod
    import rhinomcp.tools.contour_curves as contour_mod
    import rhinomcp.tools.extrude_profile as extrude_mod

    connection = MagicMock()
    connection.send_command.return_value = {"answer": "from the plugin"}
    for mod in (extrude_mod, array_mod, contour_mod):
        monkeypatch.setattr(mod, "get_rhino_connection", lambda: connection)
    return connection


def extrude(**arguments):
    from rhinomcp.tools.extrude_profile import extrude_profile

    return extrude_profile(ctx=None, **arguments)


def array(**arguments):
    from rhinomcp.tools.array_linear import array_linear

    return array_linear(ctx=None, **arguments)


def contour(**arguments):
    from rhinomcp.tools.contour_curves import contour_curves

    return contour_curves(ctx=None, **arguments)


class TestExtrudeProfileTool:
    def test_it_sends_the_profile_and_returns_the_plugins_answer(self, sent):
        result = extrude(
            outer_curve_id=OUTER,
            inner_curve_ids=[HOLE_A, HOLE_B],
            direction=[0, 0, 1],
            length=2400,
            name="shaft",
        )

        assert result == {"answer": "from the plugin"}
        sent.send_command.assert_called_once_with(
            "extrude_profile",
            {
                "outer_curve_id": OUTER,
                "inner_curve_ids": [HOLE_A, HOLE_B],
                "direction": [0, 0, 1],
                "length": 2400,
                "name": "shaft",
            },
        )

    def test_holes_default_to_none_and_name_is_left_out(self, sent):
        extrude(outer_curve_id=OUTER, direction=[1, 0, 2], length=0.5)

        sent.send_command.assert_called_once_with(
            "extrude_profile",
            {
                "outer_curve_id": OUTER,
                "inner_curve_ids": [],
                "direction": [1, 0, 2],
                "length": 0.5,
            },
        )

    @pytest.mark.parametrize(
        "arguments, complaint",
        [
            ({"direction": [0, 0], "length": 1}, "direction must be \\[x, y, z\\]"),
            ({"direction": [0, 0, "up"], "length": 1}, "direction must be \\[x, y, z\\]"),
            ({"direction": [0, 0, float("nan")], "length": 1}, "direction must be"),
            ({"direction": [0, 0, 0], "length": 1}, "direction must not be a zero vector"),
            ({"direction": [0, 0, 1], "length": 0}, "length must be a number greater than zero"),
            ({"direction": [0, 0, 1], "length": -3}, "length must be a number greater than zero"),
            ({"direction": [0, 0, 1], "length": True}, "length must be a number greater than zero"),
        ],
    )
    def test_obvious_mistakes_are_refused_without_a_round_trip(
        self, sent, arguments, complaint
    ):
        with pytest.raises(ValueError, match="extrude_profile " + complaint):
            extrude(outer_curve_id=OUTER, **arguments)

        sent.send_command.assert_not_called()


class TestArrayLinearTool:
    def test_it_sends_ids_step_and_count_and_returns_the_plugins_answer(self, sent):
        result = array(object_ids=[OUTER, HOLE_A], step=[600, 0, 0], count=7)

        assert result == {"answer": "from the plugin"}
        sent.send_command.assert_called_once_with(
            "array_linear",
            {"object_ids": [OUTER, HOLE_A], "step": [600, 0, 0], "count": 7},
        )

    def test_exactly_1000_copies_are_sent(self, sent):
        array(object_ids=[OUTER, HOLE_A], step=[1, 0, 0], count=501)

        assert sent.send_command.call_count == 1

    @pytest.mark.parametrize(
        "arguments, complaint",
        [
            ({"object_ids": [], "step": [1, 0, 0], "count": 3}, "object_ids must list at least one"),
            ({"object_ids": [OUTER, OUTER], "step": [1, 0, 0], "count": 3}, "object_ids must not repeat an id"),
            ({"object_ids": [OUTER], "step": [0, 0, 0], "count": 3}, "step must not be a zero vector"),
            ({"object_ids": [OUTER], "step": [1, 0], "count": 3}, "step must be \\[x, y, z\\]"),
            ({"object_ids": [OUTER], "step": [1, 0, 0], "count": 1}, "count must be an integer in \\[2, 1001\\]"),
            ({"object_ids": [OUTER], "step": [1, 0, 0], "count": 2.5}, "count must be an integer"),
            ({"object_ids": [OUTER], "step": [1, 0, 0], "count": 1002}, "count must be an integer in \\[2, 1001\\]"),
            (
                {"object_ids": [OUTER, HOLE_A], "step": [1, 0, 0], "count": 502},
                "would make 1002 copies \\(2 object\\(s\\) × 501 step\\(s\\)\\); the limit is 1000 per call",
            ),
        ],
    )
    def test_obvious_mistakes_are_refused_without_a_round_trip(
        self, sent, arguments, complaint
    ):
        with pytest.raises(ValueError, match="array_linear " + complaint):
            array(**arguments)

        sent.send_command.assert_not_called()


class TestContourCurvesTool:
    def test_it_sends_the_plane_stack_and_returns_the_plugins_answer(self, sent):
        result = contour(
            object_ids=[OUTER], origin=[0, 0, 300], normal=[0, 0, 5], spacing=600, count=4
        )

        assert result == {"answer": "from the plugin"}
        sent.send_command.assert_called_once_with(
            "contour_curves",
            {
                "object_ids": [OUTER],
                "origin": [0, 0, 300],
                "normal": [0, 0, 5],
                "spacing": 600,
                "count": 4,
            },
        )

    def test_an_origin_at_the_world_origin_is_allowed(self, sent):
        contour(object_ids=[OUTER], origin=[0, 0, 0], normal=[1, 0, 0], spacing=1, count=200)

        assert sent.send_command.call_count == 1

    @pytest.mark.parametrize(
        "arguments, complaint",
        [
            ({"object_ids": []}, "object_ids must list at least one"),
            ({"object_ids": [OUTER, OUTER]}, "object_ids must not repeat an id"),
            ({"origin": [0, 0]}, "origin must be \\[x, y, z\\]"),
            ({"normal": [0, 0, 0]}, "normal must not be a zero vector"),
            ({"normal": [0, 1]}, "normal must be \\[x, y, z\\]"),
            ({"spacing": 0}, "spacing must be a number greater than zero"),
            ({"spacing": -1}, "spacing must be a number greater than zero"),
            ({"count": 0}, "count must be an integer in \\[1, 200\\]"),
            ({"count": 201}, "count must be an integer in \\[1, 200\\]"),
            ({"count": 3.0}, "count must be an integer in \\[1, 200\\]"),
        ],
    )
    def test_obvious_mistakes_are_refused_without_a_round_trip(
        self, sent, arguments, complaint
    ):
        good = {
            "object_ids": [OUTER],
            "origin": [0, 0, 0],
            "normal": [0, 0, 1],
            "spacing": 1,
            "count": 3,
        }
        with pytest.raises(ValueError, match="contour_curves " + complaint):
            contour(**{**good, **arguments})

        sent.send_command.assert_not_called()


class TestThroughTheMockPlugin:
    """The tools against a 0.5.3 mock plugin over a real socket, with response
    schemas checked on the way back."""

    PORT = 19971

    @pytest.fixture
    def rhino(self):
        server = MockRhinoServer(port=self.PORT, plugin_version="0.5.3")
        server.start()
        time.sleep(0.1)
        yield server
        server.stop()

    @pytest.fixture
    def conn(self, rhino, monkeypatch):
        import rhinomcp.server as srv
        import rhinomcp.tools.array_linear as array_mod
        import rhinomcp.tools.contour_curves as contour_mod
        import rhinomcp.tools.extrude_profile as extrude_mod

        connection = srv.RhinoConnection(host="127.0.0.1", port=self.PORT)
        for mod in (extrude_mod, array_mod, contour_mod):
            monkeypatch.setattr(mod, "get_rhino_connection", lambda: connection)
        yield connection
        connection.disconnect()

    def _add(self, rhino, kind, name, layer="Default", box=None):
        created = rhino._create_object({"type": kind, "name": name})
        obj = rhino.objects[created["id"]]
        obj["layer"] = layer
        if box:
            obj["bounding_box"] = box
        rhino.undo_stack.clear()
        return created["id"]

    def test_a_profile_with_two_holes_becomes_one_solid_and_keeps_its_curves(
        self, rhino, conn
    ):
        from rhinomcp.validation import validate_response

        outer = self._add(rhino, "POLYLINE", "outer")
        holes = [self._add(rhino, "CIRCLE", "a"), self._add(rhino, "CIRCLE", "b")]
        before = set(rhino.objects)

        result = extrude(
            outer_curve_id=outer,
            inner_curve_ids=holes,
            direction=[0, 0, 4],
            length=2400,
            name="shaft",
        )

        assert validate_response("extrude_profile", result) is True
        assert result["is_solid"] is True
        assert result["inner_loop_count"] == 2
        assert result["extrusion_vector"] == [0, 0, 2400]
        assert set(rhino.objects) == before | {result["id"]}
        assert rhino.objects[result["id"]]["name"] == "shaft"
        assert len(rhino.undo_stack) == 1

    def test_a_refused_extrusion_adds_nothing(self, rhino, conn):
        outer = self._add(rhino, "POLYLINE", "outer")
        solid = self._add(rhino, "BOX", "not a curve")
        before = dict(rhino.objects)

        with pytest.raises(Exception, match=f"inner 1 curve object {MISSING} was not found"):
            extrude(outer_curve_id=outer, inner_curve_ids=[MISSING], direction=[0, 0, 1], length=1)
        with pytest.raises(Exception, match=f"Object {solid} is not a curve"):
            extrude(outer_curve_id=solid, direction=[0, 0, 1], length=1)

        assert rhino.objects == before
        assert rhino.undo_stack == []

    def test_two_objects_at_seven_stations_give_twelve_mapped_copies(self, rhino, conn):
        from rhinomcp.validation import validate_response

        post = self._add(rhino, "BOX", "post", layer="Frame::Posts")
        beam = self._add(rhino, "BOX", "beam", layer="Frame::Beams")
        rhino.objects[post]["user_strings"] = {"station": "A"}

        result = array(object_ids=[post, beam], step=[600, 0, 12.5], count=7)

        assert validate_response("array_linear", result) is True
        assert result["copy_count"] == 12
        assert result["count"] == 7
        assert result["step"] == [600, 0, 12.5]
        rows = result["copies"]
        assert [(r["source_id"], r["step_index"]) for r in rows] == [
            (source, k) for source in (post, beam) for k in range(1, 7)
        ]
        assert [r["offset"] for r in rows[:6]] == [[600 * k, 0, 12.5 * k] for k in range(1, 7)]
        assert len({r["id"] for r in rows} | {post, beam}) == 14
        for row in rows:
            copy, source = rhino.objects[row["id"]], rhino.objects[row["source_id"]]
            assert copy["layer"] == source["layer"]
            assert copy["name"] == source["name"]
            assert copy["user_strings"] == source["user_strings"]
            assert copy["bounding_box"][0] == [
                c + o for c, o in zip(source["bounding_box"][0], row["offset"])
            ]
        assert len(rhino.undo_stack) == 1

    def test_a_refused_array_adds_nothing(self, rhino, conn):
        post = self._add(rhino, "BOX", "post")
        before = dict(rhino.objects)

        with pytest.raises(Exception) as missing:
            array(object_ids=[post, MISSING], step=[1, 0, 0], count=3)
        with pytest.raises(Exception) as too_many:
            conn.send_command(
                "array_linear", {"object_ids": [post], "step": [1, 0, 0], "count": 1002}
            )

        assert missing.value.code == "not_found"
        assert MISSING in str(missing.value)
        assert too_many.value.code == "invalid_argument"
        assert "the limit is 1000 per call" in str(too_many.value)
        assert rhino.objects == before
        assert rhino.undo_stack == []

    def test_contours_report_every_plane_and_keep_open_cuts_open(self, rhino, conn):
        from rhinomcp.validation import validate_response

        box = self._add(rhino, "BOX", "box", layer="Massing", box=[[0, 0, 0], [10, 10, 10]])
        wall = self._add(rhino, "SURFACE", "wall", layer="Walls", box=[[0, 20, 0], [4, 20, 12]])

        result = contour(
            object_ids=[box, wall], origin=[0, 0, 2], normal=[0, 0, 5], spacing=4, count=4
        )

        assert validate_response("contour_curves", result) is True
        assert result["normal"] == [0, 0, 1]
        assert result["spacing"] == 4
        assert result["count"] == 4
        assert [c["source_id"] for c in result["contours"]] == [box, wall]
        box_planes, wall_planes = (c["planes"] for c in result["contours"])
        assert [p["index"] for p in box_planes] == [0, 1, 2, 3]
        assert [p["offset"] for p in box_planes] == [0, 4, 8, 12]
        assert [(p["closed_count"], p["open_count"]) for p in box_planes] == [
            (1, 0), (1, 0), (1, 0), (0, 0),
        ]
        assert [(p["closed_count"], p["open_count"]) for p in wall_planes] == [
            (0, 1), (0, 1), (0, 1), (0, 0),
        ]
        assert box_planes[3]["curve_ids"] == [] and wall_planes[3]["curve_ids"] == []
        assert result["curve_count"] == 6
        for planes, layer in ((box_planes, "Massing"), (wall_planes, "Walls")):
            for plane in planes:
                for curve_id in plane["curve_ids"]:
                    assert rhino.objects[curve_id]["layer"] == layer
        assert len(rhino.undo_stack) == 1

    def test_planes_that_miss_everything_are_an_empty_result_not_an_error(self, rhino, conn):
        box = self._add(rhino, "BOX", "box", box=[[0, 0, 0], [10, 10, 10]])
        before = dict(rhino.objects)

        result = contour(object_ids=[box], origin=[0, 0, 50], normal=[0, 0, 1], spacing=5, count=3)

        assert result["curve_count"] == 0
        assert [p["curve_ids"] for p in result["contours"][0]["planes"]] == [[], [], []]
        assert rhino.objects == before

    def test_a_refused_contour_adds_nothing(self, rhino, conn):
        box = self._add(rhino, "BOX", "box", box=[[0, 0, 0], [10, 10, 10]])
        line = self._add(rhino, "LINE", "line")
        before = dict(rhino.objects)

        with pytest.raises(Exception) as wrong_type:
            contour(object_ids=[box, line], origin=[0, 0, 5], normal=[0, 0, 1], spacing=1, count=2)
        with pytest.raises(Exception) as missing:
            contour(object_ids=[box, MISSING], origin=[0, 0, 5], normal=[0, 0, 1], spacing=1, count=2)
        with pytest.raises(Exception) as too_many:
            conn.send_command(
                "contour_curves",
                {"object_ids": [box], "origin": [0, 0, 5], "normal": [0, 0, 1], "spacing": 1, "count": 201},
            )

        assert wrong_type.value.code == "invalid_argument"
        assert f"cannot cut object {line}" in str(wrong_type.value)
        assert missing.value.code == "not_found"
        assert too_many.value.code == "invalid_argument"
        assert rhino.objects == before
        assert rhino.undo_stack == []

    def test_the_three_commands_are_listed_as_changes(self, rhino, conn):
        commands = {
            c["name"]: c for c in conn.send_command("describe_capabilities")["commands"]
        }

        for name in ("extrude_profile", "array_linear", "contour_curves"):
            assert commands[name]["read_only"] is False


class TestVersionGate:
    """A plugin older than 0.5.3 does not have the commands; the server refuses
    them with update advice and sends nothing."""

    CALLS = {
        "extrude_profile": {"outer_curve_id": OUTER, "direction": [0, 0, 1], "length": 1},
        "array_linear": {"object_ids": [OUTER], "step": [1, 0, 0], "count": 2},
        "contour_curves": {
            "object_ids": [OUTER], "origin": [0, 0, 0], "normal": [0, 0, 1],
            "spacing": 1, "count": 1,
        },
    }

    @pytest.fixture
    def old(self):
        server = MockRhinoServer(port=19972, plugin_version="0.5.2")
        server.start()
        time.sleep(0.1)
        yield server
        server.stop()

    @pytest.mark.parametrize("command", sorted(CALLS))
    def test_a_0_5_2_plugin_refuses_it_with_update_advice(self, old, command):
        import rhinomcp.server as srv

        conn = srv.RhinoConnection(host="127.0.0.1", port=19972)
        with pytest.raises(Exception) as info:
            conn.send_command(command, self.CALLS[command])
        conn.disconnect()

        assert info.value.code == "unsupported"
        assert str(info.value).startswith(
            "unsupported: The connected rhinomcp plugin (0.5.2) does not support "
            f"'{command}', which was added in plugin 0.5.3;"
        )
        assert srv.PLUGIN_UPDATE_ADVICE in str(info.value)
        assert command not in old.received_commands
        assert old.objects == {}

    def test_they_are_registered_as_0_5_3_commands(self):
        import rhinomcp.server as srv

        for command in self.CALLS:
            assert srv.COMMANDS_SINCE[command] == "0.5.3"

    def test_the_two_that_grow_with_their_input_get_the_long_timeout(self):
        import rhinomcp.server as srv

        assert {"array_linear", "contour_curves"} <= srv.LONG_RUNNING_COMMANDS
