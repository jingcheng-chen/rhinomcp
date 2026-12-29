using System;

namespace RhinoMCPPlugin;

/// <summary>
/// Marks a method on RhinoMCPFunctions as the handler for a JSON command type.
/// The reflection-based registry in RhinoMCPFunctions.GetDispatchTable() uses
/// these attributes to build the dispatch table at startup. To add a new command,
/// add a new method with this attribute — no other wiring needed.
/// </summary>
[AttributeUsage(AttributeTargets.Method, AllowMultiple = false, Inherited = false)]
public sealed class McpCommandAttribute : Attribute
{
    /// <summary>The JSON command type, e.g. "create_object". Conventionally snake_case.</summary>
    public string Name { get; }

    /// <summary>
    /// If true, the command does not change the document: the dispatcher does not
    /// wrap it in a Rhino undo record, and describe_capabilities reports it as
    /// read_only, and its answer is not kept as a last change result. Use for
    /// introspection (get_*, capture_viewport), view-only commands (set_camera,
    /// zoom_to) and commands that write a file but leave the document as it is
    /// (save_document_copy). It does not mean a repeat is harmless.
    /// Settable so call sites can use named-argument syntax: [McpCommand("foo", ReadOnly = true)].
    /// </summary>
    public bool ReadOnly { get; set; }

    /// <summary>
    /// If true, the command changes the document through undo records it handles
    /// itself (undo, redo, begin_undo_group, end_undo_group), so the dispatcher
    /// must not wrap it in a record of its own. Unlike ReadOnly, it is still
    /// reported as a mutating command.
    /// </summary>
    public bool ManagesUndo { get; set; }

    /// <summary>
    /// If true, the handler honors a params-level dry_run flag by previewing its
    /// result without mutating the document. The dispatcher rejects dry_run on any
    /// command that does not set this, and for one that does it skips the undo
    /// record and the perception blocks since a preview changes nothing.
    /// Settable for named-argument syntax: [McpCommand("foo", SupportsDryRun = true)].
    /// </summary>
    public bool SupportsDryRun { get; set; }

    /// <summary>
    /// If true, the handler honors a params-level validate_only flag by checking
    /// its input without running it, so the dispatcher treats such a call like a
    /// dry_run: no undo record, no perception blocks, no last change result.
    /// </summary>
    public bool SupportsValidateOnly { get; set; }

    public McpCommandAttribute(string name)
    {
        Name = name;
    }
}
