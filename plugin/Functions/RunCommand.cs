using System;
using System.Diagnostics;
using System.Text.RegularExpressions;
using System.Threading;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Commands;
using Rhino.Input;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    // A command that still wants input when its command string runs out waits
    // at its prompt for someone to type. The caller cannot see that prompt: it
    // only gets a timeout, and Rhino stays inside the command. A command left
    // waiting this long is cancelled, and the result names the prompt.
    private const int PromptStallMilliseconds = 1000;
    private const int PromptPollMilliseconds = 200;

    // Pause in a command string hands the next prompt to the user. A wait is
    // then what the caller asked for, so such a string is not watched.
    private static readonly Regex PauseToken = new(
        @"(?<!\S)_?Pause(?!\S)", RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);

    internal static bool WaitsForUser(string command) => PauseToken.IsMatch(command);

    // While a command runs, RunScript starts nothing. It queues the string as
    // typed input, answers true, and the running command reads it: two _-Point
    // strings gave the two ends of the line a user was drawing. A transparent
    // command ('_Zoom) does run, but after the answer, so its result is unknown
    // as well.
    private static void RefuseWhileCommandRuns()
    {
        if (!Command.InCommand()) return;
        var running = Command.GetCommandStack();
        string name = running == null || running.Length == 0
            ? null
            : Command.LookupCommandName(running[running.Length - 1], true);
        throw new McpException(
            McpException.RhinoError,
            $"Rhino is in the middle of {(string.IsNullOrEmpty(name) ? "a command" : $"the {name} command")}, so the command string was not run",
            "Ask the user to finish that command or press Esc in Rhino, then call run_command again; tools that do not use the command line, such as create_object, still work.");
    }

    [McpCommand("run_command")]
    public JObject RunCommand(JObject parameters)
    {
        string command = parameters["command"]?.ToString();
        if (string.IsNullOrEmpty(command))
        {
            throw new Exception("command is required");
        }
        RefuseWhileCommandRuns();

        bool echo = parameters["echo"]?.ToObject<bool>() ?? false;

        var doc = RhinoDoc.ActiveDoc;
        var stall = new PromptStall(PromptStallMilliseconds, PromptPollMilliseconds * 3);
        var clock = Stopwatch.StartNew();
        string stalledPrompt = null;
        bool finished = false;
        int posted = 0;
        // The timer thread only posts. Rhino is asked on its UI thread, which
        // runs posted work while a command waits for input and not while one
        // computes, so a busy command is never taken for a waiting one.
        var poll = WaitsForUser(command) ? null : new Timer(_ =>
        {
            if (Interlocked.Exchange(ref posted, 1) == 1) return;
            RhinoApp.InvokeOnUiThread(new Action(() =>
            {
                Interlocked.Exchange(ref posted, 0);
                if (finished || doc == null) return;
                // The prompt and the keystroke belong to the application, not
                // to a document, and on the Mac the active document can change
                // while a command runs. Only look and act while the document
                // this command runs in is the active one.
                bool active = RhinoDoc.ActiveDoc?.RuntimeSerialNumber == doc.RuntimeSerialNumber;
                string prompt = active && RhinoGet.InGet(doc) ? RhinoApp.CommandPrompt ?? "" : null;
                if (!stall.Observe(prompt, clock.ElapsedMilliseconds)) return;
                // The cancel event is only seen once the Get wakes, and a
                // redraw wakes it. Redraw has to be on for that, and the rest
                // of the string, with any _SetRedrawOn in it, will not run.
                RhinoApp.PostCancelEvent(doc.RuntimeSerialNumber);
                doc.Views.RedrawEnabled = true;
                doc.Views.Redraw();
                // Still at the same prompt after a cancel: wake it with a
                // keystroke. Not the first choice, because Rhino for Mac can
                // leave the "!" in the command line and ignore the Enter. Never
                // without the cancel event: at a prompt with a default value
                // the Enter accepts it, and "Radius <1.000>" drew a circle.
                if (stalledPrompt == prompt) RhinoApp.SendKeystrokes("!", true);
                stalledPrompt ??= prompt;
            }));
        }, null, PromptPollMilliseconds, PromptPollMilliseconds);

        bool previousCapture = RhinoApp.CommandWindowCaptureEnabled;
        RhinoApp.CommandWindowCaptureEnabled = true;
        bool ran = false;
        string[] lines = Array.Empty<string>();
        Exception runError = null;
        try
        {
            try
            {
                ran = RhinoApp.RunScript(command, echo);
            }
            catch (Exception ex)
            {
                runError = ex;
            }
            // Read captured output BEFORE restoring capture state, so output is
            // available even when RunScript threw.
            lines = RhinoApp.CapturedCommandWindowStrings(true) ?? Array.Empty<string>();
        }
        finally
        {
            finished = true;
            poll?.Dispose();
            RhinoApp.CommandWindowCaptureEnabled = previousCapture;
        }

        string output = lines.Length > 0 ? string.Join("\n", lines) : "";
        if (runError != null)
        {
            // Surface the exception alongside any captured output so the agent
            // sees the full picture. success=false signals the failure.
            output = string.IsNullOrEmpty(output)
                ? $"Exception: {runError.Message}"
                : $"{output}\nException: {runError.Message}";
            ran = false;
        }

        // RunScript can answer true for a string of several commands when an
        // earlier one finished and a later one was cancelled here, so a cancel
        // always makes the result a failure.
        var result = new JObject
        {
            ["success"] = ran && !stall.CancelSent,
            ["command"] = command,
            ["output"] = output
        };
        if (stall.CancelSent)
            result["cancelled_at_prompt"] = stalledPrompt ?? "";
        return result;
    }
}

/// <summary>
/// Decides when a command that waits for input has waited long enough to be
/// cancelled. It is fed observations made on Rhino's UI thread: the prompt of
/// the Get that is waiting, or null when none is, and the time. The wait is
/// counted at one prompt and over observations that follow each other
/// closely: none is made while a command computes, so a gap means the command
/// was busy, not waiting. A command that asks again after a cancel is
/// cancelled again, one stall period later.
/// </summary>
internal sealed class PromptStall
{
    private readonly long _stallMilliseconds;
    private readonly long _maxGapMilliseconds;
    private string _prompt;
    private long _waitingSince;
    private long _lastSeenWaiting;
    private long? _cancelSentAt;

    public PromptStall(long stallMilliseconds, long maxGapMilliseconds)
    {
        _stallMilliseconds = stallMilliseconds;
        _maxGapMilliseconds = maxGapMilliseconds;
    }

    /// <summary>True once Observe has asked for a cancel.</summary>
    public bool CancelSent => _cancelSentAt.HasValue;

    /// <summary>Returns true when the caller should cancel the command now.</summary>
    public bool Observe(string waitingAtPrompt, long nowMilliseconds)
    {
        if (waitingAtPrompt == null)
        {
            _prompt = null;
            return false;
        }
        if (_prompt != waitingAtPrompt || nowMilliseconds - _lastSeenWaiting > _maxGapMilliseconds)
        {
            _prompt = waitingAtPrompt;
            _waitingSince = nowMilliseconds;
        }
        _lastSeenWaiting = nowMilliseconds;
        if (nowMilliseconds - _waitingSince < _stallMilliseconds) return false;
        if (_cancelSentAt.HasValue && nowMilliseconds - _cancelSentAt.Value < _stallMilliseconds) return false;
        _cancelSentAt = nowMilliseconds;
        return true;
    }
}
