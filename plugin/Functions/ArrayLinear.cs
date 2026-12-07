using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private const int ArrayLinearMaxCopies = 1000;

    /// <summary>
    /// Copies the given objects along a world step vector. count is the number
    /// of instances including the originals, so copies land at k × step for
    /// k = 1..count−1. Every copy is computed before the first one is added, and
    /// a failed add takes back the copies this call made.
    /// </summary>
    [McpCommand("array_linear")]
    public JObject ArrayLinear(JObject parameters)
    {
        const string command = "array_linear";
        var doc = RhinoDoc.ActiveDoc;

        var step = RequireVector(parameters, "step", command);
        if (step.IsTiny(RhinoMath.ZeroTolerance))
            throw McpException.InvalidArgumentError(
                $"{command} step must not be a zero vector",
                "Pass the offset between neighbouring instances in world coordinates, for example [600, 0, 0].");

        long count = RequireInteger(parameters, "count", command);
        if (count < 2)
            throw McpException.InvalidArgumentError(
                $"{command} count must be at least 2, got {count}",
                "count is the total number of instances including the originals; 2 makes one copy of each object.");

        if (parameters["object_ids"] is JArray idArray
            && idArray.Count * (count - 1) > ArrayLinearMaxCopies)
            throw McpException.InvalidArgumentError(
                $"{command} would make {idArray.Count * (count - 1)} copies "
                + $"({idArray.Count} object(s) × {count - 1} step(s)); the limit is {ArrayLinearMaxCopies} per call",
                $"Lower count or pass fewer object_ids so that objects × (count − 1) is at most {ArrayLinearMaxCopies}.");

        var sources = RequireObjects(doc, parameters, "object_ids", command);
        int steps = (int)count - 1;

        var planned = new List<(RhinoObject source, int stepIndex, Vector3d offset, GeometryBase geometry)>();
        var addedIds = new List<Guid>();
        var addedGroups = new List<int>();
        try
        {
            foreach (var source in sources)
            {
                for (int stepIndex = 1; stepIndex <= steps; stepIndex++)
                {
                    var offset = step * stepIndex;
                    var geometry = source.Geometry?.Duplicate();
                    if (geometry == null || !geometry.Transform(Transform.Translation(offset)))
                    {
                        geometry?.Dispose();
                        throw new McpException(
                            McpException.RhinoError,
                            $"{command} could not copy object {source.Id} at step {stepIndex}",
                            "Nothing was added. Leave this object out, or copy it with modify_object.");
                    }
                    planned.Add((source, stepIndex, offset, geometry));
                }
            }

            // Like Rhino's own Copy and Array commands, the copies made at one
            // step leave their sources' groups and form new groups of their own.
            var groupsByStep = new Dictionary<(int stepIndex, int group), int>();
            var copies = new JArray();
            foreach (var (source, stepIndex, offset, geometry) in planned)
            {
                var attributes = source.Attributes.Duplicate();
                attributes.ObjectId = Guid.Empty;
                var sourceGroups = source.Attributes.GetGroupList();
                if (sourceGroups != null && sourceGroups.Length > 0)
                {
                    attributes.RemoveFromAllGroups();
                    foreach (int group in sourceGroups)
                    {
                        if (!groupsByStep.TryGetValue((stepIndex, group), out int copyGroup))
                        {
                            copyGroup = doc.Groups.Add();
                            if (copyGroup < 0)
                                throw new McpException(
                                    McpException.RhinoError,
                                    $"{command} could not create a group for the copies of object {source.Id} at step {stepIndex}",
                                    "Nothing was added. Retry once.");
                            addedGroups.Add(copyGroup);
                            groupsByStep[(stepIndex, group)] = copyGroup;
                        }
                        attributes.AddToGroup(copyGroup);
                    }
                }

                var id = doc.Objects.Add(geometry, attributes);
                if (id == Guid.Empty)
                    throw new McpException(
                        McpException.RhinoError,
                        $"{command} could not add the copy of object {source.Id} at step {stepIndex}",
                        "Nothing was added. Leave this object out, or copy it with modify_object.");
                addedIds.Add(id);
                copies.Add(new JObject
                {
                    ["source_id"] = source.Id.ToString(),
                    ["step_index"] = stepIndex,
                    ["offset"] = VectorArray(offset),
                    ["id"] = id.ToString()
                });
            }

            doc.Views.Redraw();
            return new JObject
            {
                ["copy_count"] = copies.Count,
                ["step"] = VectorArray(step),
                ["count"] = count,
                ["copies"] = copies,
                ["message"] = $"Made {copies.Count} copies of {sources.Count} object(s) across {steps} step(s)"
            };
        }
        catch
        {
            DeleteAdded(doc, addedIds);
            foreach (int group in addedGroups)
                doc.Groups.Delete(group);
            throw;
        }
        finally
        {
            foreach (var item in planned)
                item.geometry.Dispose();
        }
    }
}
