using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using GH_IO.Serialization;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Data;
using Grasshopper.Kernel.Types;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>How many created ids gh_bake lists; its bake_id selects all of them.</summary>
    public const int BakeIdCap = 200;

    /// <summary>Attribute user string that every object of one gh_bake call shares.</summary>
    public const string BakeIdKey = "rhinomcp.gh.bake_id";

    // Write a .gh copy of the active definition, published only after the written
    // file reads back, like save_document_copy. ReadOnly: the Rhino document is
    // not touched, and the definition keeps its own path and modified flag.
    [McpCommand("gh_save_document", ReadOnly = true)]
    public JObject GhSaveDocument(JObject parameters)
    {
        string destination = ResolveSaveDestination(parameters, "gh_save_document", ".gh", "Grasshopper's binary format");
        bool overwrite = OptionalBool(parameters, "overwrite", false);
        if (File.Exists(destination) && !overwrite)
            throw SaveCopyDestinationExists(destination);

        var doc = GetActiveGrasshopperDocument();
        string staging = StagingPath(destination);
        try
        {
            if (!new GH_DocumentIO(doc).SaveQuiet(staging) || !File.Exists(staging))
                throw SaveCopyWriteFailed(destination, "Grasshopper reported that the file was not written");
            CheckSavedDefinition(staging, destination, doc);
            bool overwritten = PublishStagedFile(staging, destination, overwrite);

            return new JObject
            {
                ["path"] = destination,
                ["overwritten"] = overwritten,
                ["file_size_bytes"] = new FileInfo(destination).Length,
                ["object_count"] = doc.ObjectCount,
                ["message"] = $"Saved a copy of the Grasshopper definition to {destination}"
            };
        }
        finally
        {
            DeleteStagedFile(staging);
        }
    }

    // Reads the archive only. Opening the file as a definition would create its
    // components, and a missing plug-in would show a dialog.
    private static void CheckSavedDefinition(string staging, string destination, GH_Document doc)
    {
        var saved = new HashSet<Guid>();
        try
        {
            var archive = new GH_Archive();
            var objects = archive.ReadFromFile(staging)
                ? archive.GetRootNode.FindChunk("Definition")?.FindChunk("DefinitionObjects")
                : null;
            if (objects == null)
                throw SaveCopyReadBackFailed(destination, "the written file is not a readable Grasshopper definition");
            for (int i = 0; i < objects.GetInt32("ObjectCount"); i++)
                saved.Add(objects.FindChunk("Object", i).FindChunk("Container").GetGuid("InstanceGuid"));
        }
        catch (Exception e) when (e is not McpException)
        {
            throw SaveCopyReadBackFailed(destination, e.Message);
        }
        if (!saved.SetEquals(doc.Objects.Select(obj => obj.InstanceGuid)))
            throw SaveCopyReadBackFailed(destination,
                $"it holds {saved.Count} objects, and the canvas {doc.ObjectCount}, or not the same ones");
    }

    // Add what one Grasshopper output holds to the Rhino document. Everything is
    // checked before the first object is added.
    [McpCommand("gh_bake")]
    public JObject GhBake(JObject parameters)
    {
        var rhinoDoc = RhinoDoc.ActiveDoc ?? throw new McpException(
            McpException.RhinoError, "No active Rhino document", "Open or create a document in Rhino, then retry.");
        var doc = GetActiveGrasshopperDocument();
        var obj = FindGhObject(doc, parameters);
        var output = FindOutputParam(obj, GetParamIndex(parameters, isOutput: true), GetParamName(parameters, isOutput: true))
            ?? throw McpException.InvalidArgumentError(
                $"'{obj.NickName}' has no such output",
                obj is IGH_Component component
                    ? "Its outputs are: " + string.Join(", ", component.Params.Output.Select((p, i) => $"{i} {p.Name}")) + "."
                    : "Pass a component or a parameter that holds geometry.");
        var layer = ResolveBakeLayer(rhinoDoc, OptionalString(parameters, "layer"));

        // Solves only what is out of date, so the bake matches the current inputs.
        RunGrasshopperSolution(doc, false);
        var items = CollectBakeItems(obj, output, out int skipped);

        string name = OptionalString(parameters, "name") ?? obj.NickName;
        string bakeId = Guid.NewGuid().ToString("N");
        var color = (parameters["color"] as JArray)?.Select(channel => Clamp(channel.ToObject<int>(), 0, 255)).ToArray();
        // Counted as Rhino adds them: a group bakes every member and returns no id.
        var added = new List<Guid>();
        void Track(object sender, RhinoObjectEventArgs e)
        {
            if (e.TheObject.Document == rhinoDoc && !e.TheObject.IsInstanceDefinitionGeometry)
                added.Add(e.ObjectId);
        }
        RhinoDoc.AddRhinoObject += Track;
        try
        {
            foreach (var (item, path, index) in items)
            {
                var attributes = rhinoDoc.CreateDefaultAttributes();
                attributes.LayerIndex = layer.Index;
                attributes.Name = items.Count == 1 ? name : $"{name} {path}[{index}]";
                if (color != null)
                {
                    attributes.ColorSource = ObjectColorSource.ColorFromObject;
                    attributes.ObjectColor = Color.FromArgb(color[0], color[1], color[2]);
                }
                attributes.SetUserString(BakeIdKey, bakeId);
                attributes.SetUserString("rhinomcp.gh.instance_id", obj.InstanceGuid.ToString());
                attributes.SetUserString("rhinomcp.gh.output_name", output.Name);

                int before = added.Count;
                item.BakeGeometry(rhinoDoc, attributes, out _);
                if (added.Count == before)
                    throw new McpException(
                        McpException.RhinoError,
                        $"Rhino did not accept item {index} of branch {path} ({((IGH_Goo)item).TypeName})",
                        "Check that item with gh_get_parameter_value.");
            }
        }
        catch (Exception e)
        {
            var left = added.Where(id => !rhinoDoc.Objects.Delete(id, true)).ToArray();
            string outcome = left.Length == 0
                ? "Nothing was baked"
                : "These objects were baked and could not be removed: " + string.Join(", ", left);
            throw new McpException(
                (e as McpException)?.Code ?? McpException.RhinoError,
                $"{e.Message}. {outcome}",
                (e as McpException)?.Guidance ?? "Check the output with gh_get_parameter_value.");
        }
        finally
        {
            RhinoDoc.AddRhinoObject -= Track;
        }
        rhinoDoc.Views.Redraw();

        string message = $"Baked {added.Count} object(s) to layer '{layer.FullPath}'";
        if (skipped > 0) message += $"; skipped {skipped} null or invalid item(s)";
        return new JObject
        {
            ["bake_id"] = bakeId,
            ["baked_count"] = added.Count,
            ["skipped_count"] = skipped,
            ["created_ids"] = new JArray(added.Take(BakeIdCap).Select(id => id.ToString())),
            ["ids_truncated"] = added.Count > BakeIdCap,
            ["layer"] = layer.FullPath,
            ["instance_id"] = obj.InstanceGuid.ToString(),
            ["output_name"] = output.Name,
            ["message"] = message
        };
    }

    private static Layer ResolveBakeLayer(RhinoDoc rhinoDoc, string layerName)
    {
        if (string.IsNullOrWhiteSpace(layerName))
            throw McpException.InvalidArgumentError("gh_bake needs a layer", "Pass the name or full path of an existing layer.");

        var layers = rhinoDoc.Layers.Where(l => !l.IsDeleted).ToArray();
        // A full path names one layer; "Walls" is also the last part of "Level 1::Walls".
        var match = layers.FirstOrDefault(l => string.Equals(l.FullPath, layerName, StringComparison.OrdinalIgnoreCase));
        if (match != null) return match;

        var sameName = layers.Where(l => string.Equals(l.Name, layerName, StringComparison.OrdinalIgnoreCase)).ToArray();
        if (sameName.Length == 0)
            throw new McpException(
                McpException.NotFound,
                $"Layer '{layerName}' not found",
                "Call create_layer first, or get_document_summary to list the layers.");
        if (sameName.Length > 1)
            throw McpException.InvalidArgumentError(
                $"{sameName.Length} layers are named '{layerName}'",
                "Pass one of their full paths: " + string.Join(", ", sameName.Take(5).Select(l => l.FullPath)) + ".");
        return sameName[0];
    }

    // The items of an output that Rhino can store, each with its place in the
    // data tree. Null and invalid items are counted and left out, as when
    // baking by hand.
    private static List<(IGH_BakeAwareData Item, GH_Path Path, int Index)> CollectBakeItems(
        IGH_DocumentObject obj, IGH_Param output, out int skipped)
    {
        var items = new List<(IGH_BakeAwareData, GH_Path, int)>();
        skipped = 0;
        foreach (GH_Path path in output.VolatileData.Paths)
        {
            var branch = output.VolatileData.get_Branch(path);
            for (int i = 0; i < branch.Count; i++)
            {
                if (branch[i] is not IGH_Goo { IsValid: true } goo)
                    skipped++;
                else if (goo is IGH_BakeAwareData item)
                    items.Add((item, path, i));
                else
                    throw McpException.InvalidArgumentError(
                        $"Output '{output.Name}' of '{obj.NickName}' holds {goo.TypeName} data, which cannot be baked",
                        "Choose an output that holds geometry, such as points, curves, breps or meshes.");
            }
        }
        if (items.Count == 0)
            throw McpException.InvalidArgumentError(
                skipped > 0
                    ? $"Output '{output.Name}' of '{obj.NickName}' holds only null or invalid items"
                    : $"Output '{output.Name}' of '{obj.NickName}' is empty",
                "Call gh_get_component_info to read the component's warnings and errors.");
        return items;
    }
}
