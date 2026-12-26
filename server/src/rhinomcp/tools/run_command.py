import os

from mcp.server.mcpserver import Context
from mcp.types import ToolAnnotations
from rhinomcp import get_rhino_connection, mcp, logger


def _enabled() -> bool:
    return os.getenv("RHINO_MCP_ENABLE_RUN_COMMAND", "1").lower() not in (
        "0",
        "false",
        "no",
    )


@mcp.tool(
    title="Run Rhino command",
    annotations=ToolAnnotations(
        title="Run Rhino command",
        read_only_hint=False,
        destructive_hint=True,
        open_world_hint=False,
    ),
)
def run_command(ctx: Context, command: str, echo: bool = False) -> str:
    """
    Execute a Rhino command string and return whatever the command window prints.

    This is the escape hatch for Rhino commands that do not yet have a typed MCP tool.
    Anything you can type into the Rhino command line works here, including aliases and
    macros. Prefix the command name with an underscore to force the English name (e.g.
    "_Box 0,0,0 10,10,10"). Multiple commands can be chained with newlines.

    Pair this with `get_commands` to discover what command names are available before
    invoking. Prefer the typed tools (create_object, boolean_union, etc.) when one
    exists — they are validated and return structured data.

    Parameters:
    - command: Rhino command string to execute, e.g. "_Box 0,0,0 10,10,10".
    - echo: If True, the command is echoed in the Rhino command window as it runs.
            Default False to keep the output focused on diagnostics.

    Give every input the command asks for in the command string. Nobody types
    at the Rhino command line for you: a command still waiting at a prompt after
    about a second is cancelled, and the answer names that prompt so the next
    call can add the missing input (a value, an option name, or _Enter to accept
    the default). Commands earlier in the same string have already run.

    To let the user click or type an input in Rhino, put _Pause in its place,
    e.g. "_-Circle _Pause 5". A command string with _Pause is not cancelled: the
    call answers when the user is done, or reports a timeout if that takes long.

    If a command is already running in Rhino, for example one the user started,
    nothing is sent and the call fails with an error that names that command.
    Ask the user to finish it or press Esc, then try again.

    Returns the captured command-window output as a string. Failed commands are
    prefixed with "Command failed:" so the agent can distinguish failure from
    silent success without parsing JSON.

    Safety: this tool is gated by the RHINO_MCP_ENABLE_RUN_COMMAND env var
    (default on for local dev). Set it to "0" to refuse calls before they
    reach Rhino — recommended whenever the MCP server is exposed to
    untrusted clients.
    """
    if not _enabled():
        return (
            "Error running Rhino command: disabled. Set "
            "RHINO_MCP_ENABLE_RUN_COMMAND=1 to enable."
        )
    try:
        rhino = get_rhino_connection()
        result = rhino.send_command("run_command", {"command": command, "echo": echo})
        output = (result.get("output") or "").strip()
        success = bool(result.get("success", False))

        if success:
            return output if output else "Done."
        prompt = result.get("cancelled_at_prompt")
        if prompt is not None:
            # The command ran out of input and the plugin cancelled it.
            waited = f' at the prompt "{prompt}"' if prompt else " at a prompt"
            failure = (
                f"Command failed: it was left waiting for input{waited} and was "
                "cancelled. Put every input in the command string: a value, an "
                "option name, or _Enter to accept the default. Commands earlier "
                "in the string have already run."
            )
            return f"{failure}\nCommand window:\n{output}" if output else failure
        # Failure: surface the flag explicitly. Output may still be useful diagnostic.
        if output:
            return f"Command failed: {output}"
        return "Command failed: no output captured."
    except Exception as e:
        logger.error(f"Error running Rhino command: {str(e)}")
        raise
