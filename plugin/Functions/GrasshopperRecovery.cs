using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using Grasshopper.Kernel;
using Newtonsoft.Json.Linq;
using Rhino;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private static string GrasshopperRecoveryDirectory()
    {
        string baseDir = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string dir = Path.Combine(baseDir, "RhinoMCP", "gh-recovery");
        Directory.CreateDirectory(dir);
        return dir;
    }

    private static void WriteGrasshopperRecoveryDraft(GH_Document doc)
    {
        if (doc == null) return;
        try
        {
            string dir = GrasshopperRecoveryDirectory();
            string id = doc.DocumentID.ToString("N");
            string ghPath = Path.Combine(dir, id + ".gh");
            string metaPath = Path.Combine(dir, id + ".json");
            string tmp = id + ".staging.gh";
            var io = new GH_DocumentIO { Document = doc };
            if (!io.SaveQuiet(tmp)) return;
            if (File.Exists(ghPath)) File.Delete(ghPath);
            File.Move(tmp, ghPath);
            var meta = new JObject
            {
                ["draft_id"] = id,
                ["source_path"] = string.IsNullOrEmpty(doc.FilePath) ? null : doc.FilePath,
                ["is_modified"] = doc.IsModified,
                ["object_count"] = doc.Objects.Count,
                ["rhino_document_path"] = RhinoDoc.ActiveDoc?.Path,
                ["saved_at"] = DateTime.UtcNow.ToString("o"),
                ["pid"] = System.Diagnostics.Process.GetCurrentProcess().Id
            };
            File.WriteAllText(metaPath, meta.ToString(Newtonsoft.Json.Formatting.Indented));
        }
        catch (Exception ex)
        {
            RhinoApp.WriteLine($"RhinoMCP: recovery snapshot skipped ({ex.Message})");
        }
    }

    [McpCommand("gh_list_recovery_drafts", ReadOnly = true)]
    public JObject GhListRecoveryDrafts(JObject parameters)
    {
        string dir = GrasshopperRecoveryDirectory();
        var drafts = new JArray();
        foreach (var file in Directory.GetFiles(dir, "*.gh").OrderByDescending(File.GetLastWriteTimeUtc).Take(20))
        {
            string id = Path.GetFileNameWithoutExtension(file);
            var metaPath = Path.Combine(dir, id + ".json");
            JObject meta = null;
            try { if (File.Exists(metaPath)) meta = JObject.Parse(File.ReadAllText(metaPath)); } catch { }
            drafts.Add(new JObject
            {
                ["draft_id"] = id,
                ["path"] = file,
                ["file_size_bytes"] = new FileInfo(file).Length,
                ["modified_utc"] = File.GetLastWriteTimeUtc(file).ToString("o"),
                ["metadata"] = meta
            });
        }
        return new JObject { ["directory"] = dir, ["draft_count"] = drafts.Count, ["drafts"] = drafts };
    }

    [McpCommand("gh_restore_recovery_draft")]
    public JObject GhRestoreRecoveryDraft(JObject parameters)
    {
        string draftId = OptionalString(parameters, "draft_id");
        if (string.IsNullOrWhiteSpace(draftId))
            throw McpException.InvalidArgumentError("draft_id is required.", "Call gh_list_recovery_drafts to find a draft id.");
        string file = Path.Combine(GrasshopperRecoveryDirectory(), draftId + ".gh");
        if (!File.Exists(file))
            throw new McpException(McpException.NotFound, $"Recovery draft '{draftId}' not found.", "Call gh_list_recovery_drafts to inspect available drafts.");
        var io = new GH_DocumentIO();
        if (!io.Open(file) || io.Document == null)
            throw new McpException(McpException.RhinoError, "Could not open recovery draft.", "Check the draft file and retry.");
        var document = io.Document;
        document.PreviewMode = GH_PreviewMode.Shaded;
        Grasshopper.Instances.DocumentServer.AddDocument(document);
        Grasshopper.Instances.DocumentServer.PromoteDocument(document);
        RedrawGrasshopperCanvas();
        return new JObject
        {
            ["success"] = true,
            ["draft_id"] = draftId,
            ["object_count"] = document.Objects.Count,
            ["component_count"] = document.Objects.OfType<IGH_Component>().Count(),
            ["document_id"] = document.DocumentID.ToString(),
            ["message"] = "Recovery draft opened as a new Grasshopper document; original files were not overwritten."
        };
    }

    [McpCommand("gh_open_document")]
    public JObject GhOpenDocument(JObject parameters)
    {
        string path = OptionalString(parameters, "path");
        if (string.IsNullOrWhiteSpace(path) || !File.Exists(path))
            throw McpException.InvalidArgumentError("path must be an existing .gh file on the Rhino host.", "Pass an absolute path to a .gh definition.");
        var io = new GH_DocumentIO();
        if (!io.Open(path) || io.Document == null)
            throw new McpException(McpException.RhinoError, "Could not open Grasshopper definition.", "Check the file is a valid .gh definition.");
        Grasshopper.Instances.DocumentServer.AddDocument(io.Document);
        Grasshopper.Instances.DocumentServer.PromoteDocument(io.Document);
        RedrawGrasshopperCanvas();
        return new JObject
        {
            ["success"] = true,
            ["path"] = path,
            ["object_count"] = io.Document.Objects.Count,
            ["document_id"] = io.Document.DocumentID.ToString()
        };
    }

    [McpCommand("gh_close_canvas")]
    public JObject GhCloseCanvas(JObject parameters)
    {
        var doc = GetActiveGrasshopperDocument();
        bool force = OptionalBool(parameters, "force", false);
        if (doc.IsModified && !force)
            throw McpException.InvalidArgumentError(
                "The active Grasshopper document has unsaved changes; refusing to close the canvas without force=true.",
                "Save with gh_save_document first, or pass force=true to close the editor window (the document remains in the DocumentServer).");
        var editor = Grasshopper.Instances.DocumentEditor;
        if (editor == null)
            return new JObject { ["success"] = true, ["canvas_open"] = false, ["closed"] = false, ["message"] = "Grasshopper canvas is already closed." };
        try { editor.CloseForReal(); }
        catch (Exception ex)
        {
            throw new McpException(McpException.RhinoError, $"Could not close Grasshopper canvas: {ex.Message}", "Hide the window manually; the document remains available in DocumentServer.");
        }
        return new JObject
        {
            ["success"] = true,
            ["closed"] = true,
            ["canvas_open"] = Grasshopper.Instances.ActiveCanvas != null,
            ["document_count"] = Grasshopper.Instances.DocumentServer?.DocumentCount ?? 0,
            ["message"] = "Grasshopper editor window closed; documents remain loaded in the DocumentServer."
        };
    }
}
