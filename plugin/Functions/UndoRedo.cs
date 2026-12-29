using Newtonsoft.Json.Linq;
using Rhino;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Undo the last operation in the Rhino document.
    /// </summary>
    [McpCommand("undo", ManagesUndo = true)]
    public JObject Undo(JObject parameters)
    {
        RefuseInsideUndoGroup("undo");
        var doc = RhinoDoc.ActiveDoc;

        // Get number of undo steps (default 1)
        int steps = parameters["steps"]?.ToObject<int>() ?? 1;

        uint openBefore = doc.CurrentUndoRecordSerialNumber;
        int undoneCount = 0;
        for (int i = 0; i < steps; i++)
        {
            bool undone = doc.Undo();
            EndUndoRecordLeftOpen(doc, openBefore);
            if (undone)
            {
                undoneCount++;
            }
            else
            {
                break; // No more undo records available
            }
        }

        doc.Views.Redraw();

        return new JObject
        {
            ["undone_steps"] = undoneCount,
            ["requested_steps"] = steps,
            ["message"] = undoneCount > 0
                ? $"Undid {undoneCount} operation(s)"
                : "Nothing to undo"
        };
    }

    /// <summary>
    /// Redo the last undone operation in the Rhino document.
    /// </summary>
    [McpCommand("redo", ManagesUndo = true)]
    public JObject Redo(JObject parameters)
    {
        RefuseInsideUndoGroup("redo");
        var doc = RhinoDoc.ActiveDoc;

        // Get number of redo steps (default 1)
        int steps = parameters["steps"]?.ToObject<int>() ?? 1;

        uint openBefore = doc.CurrentUndoRecordSerialNumber;
        int redoneCount = 0;
        for (int i = 0; i < steps; i++)
        {
            bool redone = doc.Redo();
            EndUndoRecordLeftOpen(doc, openBefore);
            if (redone)
            {
                redoneCount++;
            }
            else
            {
                break; // No more redo records available
            }
        }

        doc.Views.Redraw();

        return new JObject
        {
            ["redone_steps"] = redoneCount,
            ["requested_steps"] = steps,
            ["message"] = redoneCount > 0
                ? $"Redid {redoneCount} operation(s)"
                : "Nothing to redo"
        };
    }

    /// <summary>
    /// The undo record the dispatcher opened for the running command, or 0 when
    /// it has none: a read-only command or a preview, or Rhino declined it
    /// because an undo group's or a running Rhino command's record is open.
    /// The dispatcher sets it around each command and ends what is left in it.
    /// </summary>
    internal uint CurrentUndoRecord { get; set; }

    /// <summary>
    /// Refuse a command that was asked to roll back on failure while its changes
    /// would land in a record it does not own: undoing that record would take
    /// out other changes too.
    /// </summary>
    private void RequireOwnUndoRecord(RhinoDoc doc)
    {
        if (CurrentUndoRecord != 0) return;
        const string refusal = "Nothing was run: rollback_on_error is not available ";
        var group = LiveUndoGroup();
        if (group != null)
            throw new McpException(
                McpException.InvalidArgument,
                $"{refusal}while undo group '{group.Name}' is open{OwnerClause(group)}",
                "Run the script after end_undo_group, or leave rollback_on_error out.");
        if (doc != null && !doc.UndoRecordingEnabled)
            throw new McpException(
                McpException.RhinoError,
                $"{refusal}because undo is turned off in this document",
                "Turn undo back on in Rhino, or leave rollback_on_error out.");
        throw new McpException(
            McpException.RhinoError,
            $"{refusal}while Rhino is recording another undo step, usually for a command that is still running",
            "Finish or cancel the command running in Rhino, or leave rollback_on_error out.");
    }

    /// <summary>
    /// Undo everything the running command changed so far. Only for a command
    /// that passed RequireOwnUndoRecord. False when the command ended its record
    /// itself or closed the document, so there is nothing safe to undo.
    /// </summary>
    private bool RollBackCurrentCommand(RhinoDoc doc)
    {
        if (RhinoDoc.FromRuntimeSerialNumber(doc.RuntimeSerialNumber) == null
            || doc.CurrentUndoRecordSerialNumber != CurrentUndoRecord)
            return false;

        // Rhino drops a record that recorded nothing, and Undo would then revert
        // the step before it, which is the user's. This event makes the record
        // worth keeping, so Undo always finds this one.
        doc.AddCustomUndoEvent("MCP: roll back", (sender, args) => { });
        doc.EndUndoRecord(CurrentUndoRecord);
        CurrentUndoRecord = 0;

        uint openBefore = doc.CurrentUndoRecordSerialNumber;
        bool undone = doc.Undo();
        EndUndoRecordLeftOpen(doc, openBefore);
        // A redo would bring the failed half of the script back.
        if (undone) doc.ClearRedoRecords();
        doc.Views.Redraw();
        return undone;
    }

    // Called outside a command, as the bridge calls them, RhinoDoc.Undo and
    // RhinoDoc.Redo leave the undo record Rhino opens for the step recording
    // (seen on Rhino 8.37 for macOS). Left open, every later change lands in
    // that record, the next Undo finds nothing to revert, and Rhino declines
    // every new record. End it after each step; a record that was already open
    // before (a running command's) is not ours to end.
    private static void EndUndoRecordLeftOpen(RhinoDoc doc, uint openBefore)
    {
        uint open = doc.CurrentUndoRecordSerialNumber;
        if (open != 0 && open != openBefore)
            doc.EndUndoRecord(open);
    }
}
