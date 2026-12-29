using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("fillet_edges")]
    public JObject FilletEdges(JObject parameters) => FilletOrChamferEdgesInternal(parameters, false);

    [McpCommand("chamfer_edges")]
    public JObject ChamferEdges(JObject parameters) => FilletOrChamferEdgesInternal(parameters, true);

    private JObject FilletOrChamferEdgesInternal(JObject parameters, bool chamfer)
    {
        var doc = RhinoDoc.ActiveDoc;
        string objectId = OptionalString(parameters, "object_id") ?? throw McpException.InvalidArgumentError("object_id is required.", "Pass a Brep/Extrusion object id from get_objects.");
        var obj = doc.Objects.Find(McpException.ParseGuid(objectId)) ?? throw McpException.ObjectNotFound(objectId);
        Brep source = obj.Geometry switch { Brep b => b, Extrusion ext => ext.ToBrep(), _ => null };
        if (source == null || !source.IsValid)
            throw McpException.InvalidArgumentError("object_id must reference a valid Brep or Extrusion.", "Convert or choose a Brep object before filleting.");
        double radius = parameters["radius"]?.ToObject<double>() ?? parameters["distance"]?.ToObject<double>() ?? 0;
        if (radius <= 0) throw McpException.InvalidArgumentError("radius/distance must be positive.", "Pass a positive fillet radius or chamfer distance in model units.");
        var edgeIndices = new List<int>();
        if (parameters["edge_indices"] is JArray arr)
            edgeIndices.AddRange(arr.Select(t => t.ToObject<int>()));
        else
            edgeIndices.AddRange(Enumerable.Range(0, source.Edges.Count));
        if (edgeIndices.Count == 0 || edgeIndices.Any(i => i < 0 || i >= source.Edges.Count))
            throw McpException.InvalidArgumentError("edge_indices contains an out-of-range edge index.", $"Valid edge indices are 0..{source.Edges.Count - 1}.");
        double tol = doc.ModelAbsoluteTolerance;
        Brep[] results = null;
        try
        {
            var radii = edgeIndices.Select(_ => radius).ToArray();
            results = Brep.CreateFilletEdges(source, edgeIndices, radii, radii, chamfer ? BlendType.Chamfer : BlendType.Fillet, RailType.RollingBall, tol);
        }
        catch (Exception ex)
        {
            throw DiagnosticFilletFailure(source, edgeIndices, radius, chamfer, ex.Message);
        }
        if (results == null || results.Length == 0)
            throw DiagnosticFilletFailure(source, edgeIndices, radius, chamfer, "Rhino returned no result.");
        var result = results[0];
        result.Faces.ShrinkFaces();
        result.Compact();
        if (!result.IsValid || !result.IsSolid)
            throw DiagnosticFilletFailure(source, edgeIndices, radius, chamfer, "Result is invalid or not closed.");
        string name = OptionalString(parameters, "name");
        var attr = new ObjectAttributes();
        if (!string.IsNullOrEmpty(name)) attr.Name = name;
        bool deleteSources = OptionalBool(parameters, "delete_sources", true);
        var id = doc.Objects.AddBrep(result, attr);
        if (deleteSources) doc.Objects.Delete(obj.Id, true);
        doc.Views.Redraw();
        var volume = VolumeMassProperties.Compute(result);
        return new JObject
        {
            ["success"] = true,
            ["id"] = id.ToString(),
            ["operation"] = chamfer ? "chamfer" : "fillet",
            ["radius"] = radius,
            ["edge_count"] = edgeIndices.Count,
            ["is_valid"] = result.IsValid,
            ["is_solid"] = result.IsSolid,
            ["face_count"] = result.Faces.Count,
            ["volume"] = volume?.Volume,
            ["message"] = $"Applied { (chamfer ? "chamfer" : "fillet") } to {edgeIndices.Count} edge(s)."
        };
    }

    private McpException DiagnosticFilletFailure(Brep source, List<int> edges, double radius, bool chamfer, string reason)
    {
        double minEdge = source.Edges.Count > 0 ? source.Edges.Min(e => e.GetLength()) : 0;
        double maxRadius = source.Edges.Count > 0 ? source.Edges.Max(e => e.GetLength()) / 2.0 : 0;
        return new McpException(
            McpException.InvalidArgument,
            $"{(chamfer ? "Chamfer" : "Fillet")} failed for {edges.Count} edge(s) at radius {radius}: {reason}. Source faces={source.Faces.Count}, edges={source.Edges.Count}, min_edge_length={minEdge:F3}, max_edge_length/2={maxRadius:F3}.",
            "Try a smaller radius, select fewer edges with edge_indices, or inspect periodic seams/naked edges. The document was left unchanged.");
    }
}
