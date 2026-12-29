using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Data;
using Grasshopper.Kernel.Special;
using Grasshopper.Kernel.Types;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("gh_save_document", ReadOnly = true)]
    public JObject GhSaveDocument(JObject parameters)
    {
        string savePath = OptionalString(parameters, "path");
        if (string.IsNullOrWhiteSpace(savePath))
            throw McpException.InvalidArgumentError("path is required.", "Pass an absolute .gh path on the Rhino host.");
        var doc = GetActiveGrasshopperDocument();
        bool overwrite = OptionalBool(parameters, "overwrite", false);
        string trimmed = savePath.Trim();
        if (trimmed.StartsWith("~", StringComparison.Ordinal) || !Path.IsPathRooted(trimmed))
            throw McpException.InvalidArgumentError("path must be absolute and cannot start with ~.", "Pass a full path such as C:\\temp\\graph.gh.");
        string fullPath = Path.GetFullPath(trimmed);
        if (!fullPath.EndsWith(".gh", StringComparison.OrdinalIgnoreCase))
            throw McpException.InvalidArgumentError("path must end in .gh.", "Use a .gh extension for Grasshopper definitions.");
        string dir = Path.GetDirectoryName(fullPath);
        if (string.IsNullOrEmpty(dir) || !Directory.Exists(dir))
            throw new McpException(McpException.NotFound, $"Target directory does not exist: '{dir}'.", "Create the directory first or choose an existing folder.");
        if (File.Exists(fullPath) && !overwrite)
            throw McpException.InvalidArgumentError($"File already exists: '{fullPath}'.", "Pass overwrite=true or choose a new path.");

        string beforePath = doc.FilePath;
        bool beforeModified = doc.IsModified;
        int objectCount = doc.Objects.Count;
        int componentCount = doc.Objects.OfType<IGH_Component>().Count();
        int groupCount = doc.Objects.OfType<GH_Group>().Count();
        var guids = new HashSet<Guid>(doc.Objects.Select(o => o.InstanceGuid));
        bool existed = File.Exists(fullPath);
        string staging = Path.Combine(dir, "." + Path.GetFileNameWithoutExtension(fullPath) + "." + Guid.NewGuid().ToString("N") + ".staging.gh");
        bool moved = false;
        try
        {
            var io = new GH_DocumentIO { Document = doc };
            if (!io.SaveQuiet(staging))
                throw new McpException(McpException.RhinoError, "Grasshopper could not write the staging .gh file.", "Check the graph and target permissions, then retry.");

            var readBack = new GH_DocumentIO();
            if (!readBack.Open(staging) || readBack.Document == null)
                throw new McpException(McpException.RhinoError, "Written .gh file could not be reopened for verification.", "The target was not replaced.");
            var readGuids = new HashSet<Guid>(readBack.Document.Objects.Select(o => o.InstanceGuid));
            if (readBack.Document.Objects.Count != objectCount || !guids.SetEquals(readGuids))
                throw new McpException(McpException.RhinoError, "Written .gh read-back object set does not match the active document.", "The target was not replaced.");

            File.Move(staging, fullPath, overwrite);
            moved = true;
            return new JObject
            {
                ["success"] = true,
                ["path"] = fullPath,
                ["overwritten"] = existed,
                ["file_size_bytes"] = new FileInfo(fullPath).Length,
                ["readback"] = new JObject
                {
                    ["object_count"] = readBack.Document.Objects.Count,
                    ["component_count"] = readBack.Document.Objects.OfType<IGH_Component>().Count(),
                    ["group_count"] = readBack.Document.Objects.OfType<GH_Group>().Count()
                },
                ["before"] = new JObject { ["file_path"] = beforePath, ["is_modified"] = beforeModified },
                ["after"] = new JObject { ["file_path"] = doc.FilePath, ["is_modified"] = doc.IsModified },
                ["message"] = $"Saved Grasshopper document to {fullPath}"
            };
        }
        catch (McpException) { throw; }
        catch (Exception ex)
        {
            throw new McpException(McpException.RhinoError, $"Could not save Grasshopper document to '{fullPath}': {ex.Message}",
                "Close any program holding the target file, check permissions, or choose another path.");
        }
        finally
        {
            if (!moved && File.Exists(staging))
            {
                try { File.Delete(staging); } catch { }
            }
        }
    }

    [McpCommand("gh_bake")]
    public JObject GhBake(JObject parameters)
    {
        var doc = GetActiveGrasshopperDocument();
        var rhinoDoc = RhinoDoc.ActiveDoc;
        if (rhinoDoc == null)
            throw new McpException(McpException.RhinoError, "No active Rhino document.", "Open a Rhino document before baking.");
        string instanceId = OptionalString(parameters, "instance_id");
        if (string.IsNullOrWhiteSpace(instanceId) || !Guid.TryParse(instanceId, out var guid))
            throw McpException.InvalidArgumentError("instance_id must be the output component's instance GUID.", "Get a valid component id from gh_list_components or gh_get_graph.");
        var obj = doc.FindObject(guid, true);
        if (obj == null)
            throw McpException.ObjectNotFound(instanceId);
        var outputParam = FindOutputParam(obj, GetParamIndex(parameters, isOutput: true), GetParamName(parameters, isOutput: true));
        if (outputParam == null)
            throw McpException.InvalidArgumentError("Output parameter not found on the component.", "Pass output_name or output_index for an existing output port.");
        string layerName = OptionalString(parameters, "layer");
        if (string.IsNullOrWhiteSpace(layerName))
            throw McpException.InvalidArgumentError("layer is required.", "Pass an existing layer name or full path (use create_layer first).");
        var layerMatches = rhinoDoc.Layers.Where(l => !l.IsDeleted &&
            (string.Equals(l.FullPath, layerName, StringComparison.OrdinalIgnoreCase) || string.Equals(l.Name, layerName, StringComparison.OrdinalIgnoreCase))).ToList();
        if (layerMatches.Count == 0)
            throw new McpException(McpException.NotFound, $"Layer '{layerName}' not found.", "Call get_document_summary to list layers, or create_layer first.");
        if (layerMatches.Count > 1)
            throw McpException.InvalidArgumentError($"Layer name '{layerName}' is ambiguous.", "Pass the full layer path.");
        int layerIndex = layerMatches[0].Index;

        bool recompute = OptionalBool(parameters, "recompute", false);
        if (recompute)
            RunGrasshopperSolution(doc, false);
        if (!ParamHasData(outputParam))
        {
            throw McpException.InvalidArgumentError("Selected output has no data.", "Call gh_run_solution first or pass recompute=true.");
        }

        string baseName = OptionalString(parameters, "name");
        int? red = null, green = null, blue = null;
        if (parameters["color"] is JArray color && color.Count == 3)
        {
            red = Clamp(color[0].ToObject<int>(), 0, 255);
            green = Clamp(color[1].ToObject<int>(), 0, 255);
            blue = Clamp(color[2].ToObject<int>(), 0, 255);
        }

        var items = new List<(GeometryBase Geometry, string PathName, int Index)>();
        int dataCount = outputParam.VolatileData.DataCount;
        foreach (GH_Path path in outputParam.VolatileData.Paths)
        {
            int index = 0;
            foreach (var goo in outputParam.VolatileData.get_Branch(path))
            {
                var geometry = ExtractRhinoGeometry(goo);
                if (geometry == null || !geometry.IsValid)
                    throw new McpException("unsupported", $"Output item at path {path} index {index} is null, unsupported or invalid geometry.",
                        "Inspect or clean the graph output before baking; no objects were added.");
                items.Add((geometry, path.ToString(), index));
                index++;
            }
        }
        if (items.Count == 0)
            throw McpException.InvalidArgumentError("Selected output has no geometry items to bake.", "Run the solution and choose a populated output.");

        string bakeId = Guid.NewGuid().ToString("N");
        var createdIds = new JArray();
        var names = new JArray();
        var added = new List<Guid>();
        try
        {
            for (int i = 0; i < items.Count; i++)
            {
                var item = items[i];
                var attr = new ObjectAttributes
                {
                    LayerIndex = layerIndex,
                    Name = items.Count == 1
                        ? (string.IsNullOrWhiteSpace(baseName) ? obj.NickName : baseName)
                        : ((string.IsNullOrWhiteSpace(baseName) ? obj.NickName : baseName) + " [" + item.PathName + ";" + item.Index + "]")
                };
                if (red.HasValue)
                {
                    attr.ColorSource = ObjectColorSource.ColorFromObject;
                    attr.ObjectColor = Color.FromArgb(red.Value, green.Value, blue.Value);
                }
                attr.SetUserString("rhinomcp.gh.bake_id", bakeId);
                attr.SetUserString("rhinomcp.gh.instance_id", obj.InstanceGuid.ToString());
                attr.SetUserString("rhinomcp.gh.output_name", outputParam.Name);
                attr.SetUserString("rhinomcp.gh.tree_path", item.PathName);
                Guid addedId;
                switch (item.Geometry)
                {
                    case Brep brep: addedId = rhinoDoc.Objects.AddBrep(brep, attr); break;
                    case Mesh mesh: addedId = rhinoDoc.Objects.AddMesh(mesh, attr); break;
                    case Curve curve: addedId = rhinoDoc.Objects.AddCurve(curve, attr); break;
                    case Extrusion extrusion: addedId = rhinoDoc.Objects.AddExtrusion(extrusion, attr); break;
                    case Surface surface: addedId = rhinoDoc.Objects.AddSurface(surface, attr); break;
                    default:
                        throw new McpException("unsupported", $"Unsupported geometry type {item.Geometry.GetType().Name}.", "Bake Brep, Mesh, Curve, Surface or Extrusion outputs.");
                }
                if (addedId == Guid.Empty) throw new McpException(McpException.RhinoError, "Rhino refused to add baked geometry.", "Check the active document and layer.");
                added.Add(addedId);
                createdIds.Add(addedId.ToString());
                names.Add(attr.Name);
            }
        }
        catch (Exception ex)
        {
            var cleanupErrors = new List<string>();
            foreach (var id in added)
            {
                try { if (!rhinoDoc.Objects.Delete(id, true)) cleanupErrors.Add(id.ToString()); } catch { cleanupErrors.Add(id.ToString()); }
            }
            if (ex is McpException me) throw new McpException(me.Code, me.Message + (cleanupErrors.Count > 0 ? $" Cleanup failed for: {string.Join(", ", cleanupErrors)}" : ""), me.Guidance);
            throw new McpException(McpException.RhinoError, $"Bake failed and partial objects were cleaned up: {ex.Message}", "Retry after checking the graph output and target layer.");
        }
        rhinoDoc.Views.Redraw();
        return new JObject
        {
            ["success"] = true,
            ["bake_id"] = bakeId,
            ["created_ids"] = createdIds,
            ["baked_count"] = added.Count,
            ["names"] = names,
            ["layer"] = layerMatches[0].FullPath,
            ["source"] = new JObject
            {
                ["instance_id"] = obj.InstanceGuid.ToString(),
                ["output_name"] = outputParam.Name,
                ["data_count"] = dataCount,
                ["branch_count"] = outputParam.VolatileData.PathCount
            },
            ["message"] = $"Baked {added.Count} item(s) to layer '{layerMatches[0].FullPath}'"
        };
    }

    private static GeometryBase ExtractRhinoGeometry(object item)
    {
        if (item == null) return null;
        switch (item)
        {
            case GH_Curve curve when curve.Value != null:
                return curve.Value.DuplicateCurve();
            case GH_Circle circle:
                return circle.Value.ToNurbsCurve();
            case GH_Arc arc:
                return arc.Value.ToNurbsCurve();
            case GH_Line line:
                return line.Value.ToNurbsCurve();
            case GH_Brep brep when brep.Value != null:
                return brep.Value.DuplicateBrep();
            case GH_Surface surface when surface.Value != null:
                return surface.Value.Duplicate();
            case GH_Mesh mesh when mesh.Value != null:
                return mesh.Value.DuplicateMesh();
        }
        if (item is IGH_Goo goo)
        {
            object value = goo.ScriptVariable();
            if (value is GeometryBase geometry)
                return geometry.Duplicate();
            if (value is Circle valueCircle)
                return valueCircle.ToNurbsCurve();
            if (value is Arc valueArc)
                return valueArc.ToNurbsCurve();
            if (value is Line valueLine)
                return valueLine.ToNurbsCurve();
        }
        return null;
    }
}
