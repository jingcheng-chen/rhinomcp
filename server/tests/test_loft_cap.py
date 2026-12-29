"""Transport behavior for optional planar end caps on lofts."""

from unittest.mock import Mock, patch

import pytest

from rhinomcp.server import PARAMS_SINCE
from rhinomcp.tools.advanced_geometry import loft


@pytest.mark.parametrize("options", [{}, {"cap_planar_ends": True}])
def test_loft_cap_option_is_forwarded(options):
    connection = Mock()
    connection.send_command.return_value = {"result_ids": ["id"], "message": "created"}
    with patch(
        "rhinomcp.tools.advanced_geometry.get_rhino_connection", return_value=connection
    ):
        result = loft(None, ["a", "b"], **options)
    assert result == {"success": True, "result_ids": ["id"], "message": "created"}
    connection.send_command.assert_called_once_with(
        "loft",
        {
            "curve_ids": ["a", "b"],
            "closed": False,
            "loft_type": 0,
            "cap_planar_ends": options.get("cap_planar_ends", False),
        },
    )


def test_loft_cap_is_refused_by_a_plugin_that_would_ignore_it():
    assert PARAMS_SINCE["loft"] == {"cap_planar_ends": ("0.5.5", False)}
