using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;

namespace RhinoMCPPlugin.Functions;

/// <summary>
/// The last change result: what the most recent change a session made was
/// answered with, kept whether or not the client received the answer.
///
/// A command runs to the end even when its client has stopped waiting: the
/// server gave up on the socket, or the MCP client gave up on the tool call.
/// The answer is then lost, and a client that takes the silence for a failure
/// repeats the change. get_last_change_result lets it ask instead.
///
/// A change is every command not marked ReadOnly, the same rule
/// describe_capabilities reports as read_only=false. A failed change is kept
/// too, so an older success is never mistaken for the answer to a newer
/// command. A dry_run changes nothing and is not kept.
///
/// One result per session, replaced by that session's next change and by
/// nothing else: no time limit, and it outlives its document. Results are
/// kept only for clients that send a session token, since a connection does
/// not survive the timeout this exists for. They are dropped when the server
/// stops.
/// </summary>
public partial class RhinoMCPFunctions
{
    /// <summary>How many sessions' results are kept, most recently changed first out last.</summary>
    public const int MaxLastChangeSessions = 16;

    private sealed class LastChange
    {
        public string Command;
        public JObject Response;
        public DateTime FinishedAtUtc;
        public string DocumentName;
        public long Order;
    }

    private readonly Dictionary<string, LastChange> _lastChanges = new Dictionary<string, LastChange>(StringComparer.Ordinal);
    private readonly object _lastChangesLock = new object();
    private long _lastChangeOrder;

    /// <summary>
    /// Called by the dispatcher with every command's response envelope
    /// ({status, result} or {status, message, code, guidance}).
    /// </summary>
    internal void RecordChangeResult(string session, string commandType, JObject parameters, JObject response)
    {
        if (string.IsNullOrEmpty(session) || string.IsNullOrEmpty(commandType) || response == null) return;
        if (!GetDispatchTable().TryGetValue(commandType, out var entry) || entry.ReadOnly) return;
        if (parameters?["dry_run"]?.Type == JTokenType.Boolean && parameters["dry_run"].ToObject<bool>()) return;

        string documentName = RhinoDoc.ActiveDoc?.Name;
        lock (_lastChangesLock)
        {
            _lastChanges[session] = new LastChange
            {
                Command = commandType,
                Response = response,
                FinishedAtUtc = DateTime.UtcNow,
                DocumentName = string.IsNullOrEmpty(documentName) ? null : documentName,
                Order = ++_lastChangeOrder,
            };
            while (_lastChanges.Count > MaxLastChangeSessions)
            {
                string oldest = _lastChanges.OrderBy(pair => pair.Value.Order).First().Key;
                _lastChanges.Remove(oldest);
            }
        }
    }

    /// <summary>Drops every kept result. Called when the server stops.</summary>
    internal void ForgetLastChangeResults()
    {
        lock (_lastChangesLock)
        {
            _lastChanges.Clear();
        }
    }

    [McpCommand("get_last_change_result", ReadOnly = true)]
    public JObject GetLastChangeResult(JObject parameters)
    {
        string session = CurrentSession;
        LastChange kept = null;
        if (!string.IsNullOrEmpty(session))
        {
            lock (_lastChangesLock)
            {
                _lastChanges.TryGetValue(session, out kept);
            }
        }

        if (kept == null)
        {
            return new JObject
            {
                ["found"] = false,
                ["message"] = string.IsNullOrEmpty(session)
                    ? "Change results are kept only for clients that send a session token."
                    : "No change result is kept for this session."
            };
        }

        string status = kept.Response["status"]?.ToString() == "success" ? "success" : "error";
        var answer = new JObject
        {
            ["found"] = true,
            ["command"] = kept.Command,
            ["status"] = status,
            ["seconds_ago"] = Math.Round(Math.Max(0, (DateTime.UtcNow - kept.FinishedAtUtc).TotalSeconds), 1),
            ["document_name"] = kept.DocumentName,
        };
        if (status == "success")
        {
            // DeepClone: the kept result stays as it was answered, whatever a
            // caller's serializer or a later ask does with this copy.
            answer["result"] = kept.Response["result"]?.DeepClone() ?? new JObject();
        }
        else
        {
            var error = new JObject { ["message"] = kept.Response["message"]?.ToString() ?? "Unknown error" };
            if (kept.Response["code"] != null) error["code"] = kept.Response["code"].ToString();
            if (kept.Response["guidance"] != null) error["guidance"] = kept.Response["guidance"].ToString();
            answer["error"] = error;
        }
        answer["message"] = $"Last change by this session: '{kept.Command}', {status}.";
        return answer;
    }
}
