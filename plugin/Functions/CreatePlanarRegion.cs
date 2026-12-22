using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Creates exactly one open planar Brep face from validated boundary curves.
    /// Input document objects are never modified or deleted.
    /// </summary>
    [McpCommand("create_planar_region")]
    public JObject CreatePlanarRegion(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        var outerText = parameters["outer_curve_id"]?.ToString();
        var innerTexts = parameters["inner_curve_ids"]?.ToObject<List<string>>()
            ?? new List<string>();
        var name = parameters["name"]?.ToString();

        using var profile = BuildPlanarProfile(doc, outerText, innerTexts, "create_planar_region");
        var result = profile.Region;

        var attributes = new ObjectAttributes();
        if (!string.IsNullOrEmpty(name))
            attributes.Name = name;
        var resultId = doc.Objects.AddBrep(result, attributes);
        if (resultId == Guid.Empty)
            throw new InvalidOperationException("Failed to add the planar region to the document");

        doc.Views.Redraw();
        return new JObject
        {
            ["success"] = true,
            ["id"] = resultId.ToString(),
            ["face_count"] = result.Faces.Count,
            ["loop_count"] = result.Loops.Count,
            ["outer_loop_count"] = profile.OuterLoopCount,
            ["inner_loop_count"] = profile.InnerLoopCount,
            ["message"] = $"Created one planar Brep face with {profile.InnerLoopCount} inner loop(s)"
        };
    }
}
