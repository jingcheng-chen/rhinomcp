using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Extrudes a planar profile (one outer loop, any number of holes) into one
    /// closed solid Brep. The profile is checked exactly as create_planar_region
    /// checks it; the source curves stay in the document.
    /// </summary>
    [McpCommand("extrude_profile")]
    public JObject ExtrudeProfile(JObject parameters)
    {
        const string command = "extrude_profile";
        var doc = RhinoDoc.ActiveDoc;
        var outerText = parameters["outer_curve_id"]?.ToString();
        var innerTexts = parameters["inner_curve_ids"]?.ToObject<List<string>>()
            ?? new List<string>();
        var name = parameters["name"]?.ToString();

        var direction = RequireVector(parameters, "direction", command);
        double length = RequireNumber(parameters, "length", command);
        if (length <= 0)
            throw McpException.InvalidArgumentError(
                $"{command} length must be positive, got {length}",
                "Pass a length greater than zero in model units; reverse direction to extrude the other way.");
        var unit = direction;
        if (!unit.Unitize())
            throw McpException.InvalidArgumentError(
                $"{command} direction must not be a zero vector",
                "Pass a direction that leaves the profile plane, for example the plane normal.");
        var vector = unit * length;

        using var profile = BuildPlanarProfile(doc, outerText, innerTexts, command);

        // BrepFace.CreateExtrusion does not fail for a path lying in the profile
        // plane: it returns a flat Brep that still reports IsValid and IsSolid.
        // So the direction is checked here, against the plane itself.
        double angleFromPlane = Math.Asin(Math.Min(1.0, Math.Abs(unit * profile.Plane.Normal)));
        if (angleFromPlane <= doc.ModelAngleToleranceRadians)
            throw McpException.InvalidArgumentError(
                $"{command} direction lies in the plane of outer curve {outerText}, so the extrusion would have no volume",
                "Pass a direction that leaves the profile plane; its normal is "
                + $"[{profile.Plane.Normal.X:0.######}, {profile.Plane.Normal.Y:0.######}, {profile.Plane.Normal.Z:0.######}].");

        var start = profile.Plane.Origin;
        using var path = new LineCurve(start, start + vector);
        using var solid = profile.Face.CreateExtrusion(path, true);
        if (solid == null)
            throw new McpException(
                McpException.RhinoError,
                $"Rhino could not extrude the profile of outer curve {outerText}",
                "Check the profile with create_planar_region, then retry.");

        // The capped extrusion comes back inside out when the path runs along the
        // face normal, and right way round when it runs against it.
        if (solid.SolidOrientation == BrepSolidOrientation.Inward)
            solid.Flip();

        using var properties = solid.IsSolid ? VolumeMassProperties.Compute(solid) : null;
        double volume = properties == null ? 0.0 : Math.Abs(properties.Volume);
        // The model tolerance is a length, so it is no measure for a volume: in
        // a metre document it would refuse a valid 0.1 × 0.1 × 0.9 post.
        if (!solid.IsValid || !solid.IsSolid || volume <= RhinoMath.ZeroTolerance)
            throw new McpException(
                McpException.RhinoError,
                $"Extruding the profile of outer curve {outerText} did not produce one valid closed solid",
                "Check the profile with create_planar_region and the direction, then retry.");

        var attributes = doc.CreateDefaultAttributes();
        if (!string.IsNullOrEmpty(name))
            attributes.Name = name;
        var resultId = doc.Objects.AddBrep(solid, attributes);
        if (resultId == Guid.Empty)
            throw new McpException(
                McpException.RhinoError,
                $"Failed to add the extrusion of outer curve {outerText} to the document",
                "Nothing was added. Retry once.");

        doc.Views.Redraw();
        return new JObject
        {
            ["id"] = resultId.ToString(),
            ["is_solid"] = true,
            ["face_count"] = solid.Faces.Count,
            ["inner_loop_count"] = profile.InnerLoopCount,
            ["extrusion_vector"] = VectorArray(vector),
            ["volume"] = volume,
            ["message"] = $"Extruded one closed solid with {profile.InnerLoopCount} through-opening(s)"
        };
    }
}
