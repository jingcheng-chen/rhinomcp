"""validate_only and rollback_on_error on execute_rhinocommon_csharp_code."""

from unittest.mock import Mock, patch

import pytest

from rhinomcp.server import PARAMS_SINCE
from rhinomcp.tools.execute_rhinocommon_csharp_code import (
    execute_rhinocommon_csharp_code,
)


@pytest.mark.parametrize(
    "options",
    [{}, {"validate_only": True}, {"rollback_on_error": True}],
)
def test_only_the_options_in_use_are_sent(options):
    connection = Mock()
    connection.send_command.return_value = {"success": True, "output": ""}
    with patch(
        "rhinomcp.tools.execute_rhinocommon_csharp_code.get_rhino_connection",
        return_value=connection,
    ):
        execute_rhinocommon_csharp_code(ctx=None, code="x();", **options)
    connection.send_command.assert_called_once_with(
        "execute_rhinocommon_csharp_code", {"code": "x();", **options}
    )


def test_an_older_plugin_would_run_a_script_it_was_asked_to_compile():
    assert PARAMS_SINCE["execute_rhinocommon_csharp_code"] == {
        "validate_only": ("0.5.5", False),
        "rollback_on_error": ("0.5.5", False),
    }
