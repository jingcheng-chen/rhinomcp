using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Geometry;
using Rhino.DocObjects;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("cut_holes")]
    public JObject CutHoles(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        string bodyId = OptionalString(parameters, "body_id") ?? throw new ArgumentException("body_id is required.");
        if (!Guid.TryParse(bodyId, out var bodyGuid))
            throw McpException.InvalidGuid(bodyId);
        var bodyObj = doc.Objects.Find(bodyGuid);
        if (bodyObj == null)
            throw McpException.ObjectNotFound(bodyId);
        Brep body = bodyObj.Geometry switch
        {
            Brep b => b,
            Extrusion ext => ext.ToBrep(),
            _ => null
        };
        if (body == null || !body.IsValid || !body.IsSolid)
            throw McpException.InvalidArgumentError(
                "body_id must reference a valid closed Brep or Extrusion solid.",
                "Pick a closed solid id from get_objects or analyze_objects before cutting holes.");

        var origin = ReadPoint3(parameters["origin"], "origin");
        var normal = ReadVector3(parameters["normal"], "normal");
        if (!normal.Unitize())
            throw McpException.InvalidArgumentError(
                "normal must be a non-zero vector.",
                "Pass the outward surface normal, for example [0,0,1].");

        var holes = parameters["holes"] as JArray;
        if (holes == null || holes.Count == 0)
            throw McpException.InvalidArgumentError(
                "holes must contain at least one hole.",
                "Each hole needs x, y, diameter and depth (a positive number or 'through').");

        var plane = new Plane(origin, normal);
        var bbox = body.GetBoundingBox(true);
        double extent = 0;
        foreach (var corner in bbox.GetCorners())
        {
            double dx = corner.X - origin.X, dy = corner.Y - origin.Y, dz = corner.Z - origin.Z;
            extent = Math.Max(extent, Math.Abs(dx * normal.X + dy * normal.Y + dz * normal.Z));
        }
        if (extent <= 0) extent = bbox.Diagonal.Length;

        double tolerance = doc.ModelAbsoluteTolerance;
        var cutters = new List<Brep>();
        var holeSummaries = new JArray();

        for (int i = 0; i < holes.Count; i++)
        {
            if (holes[i] is not JObject h)
                throw McpException.InvalidArgumentError($"holes[{i}] must be an object.", "Specify x, y, diameter and depth for each hole.");
            double x = RequireNumber(h, "x");
            double y = RequireNumber(h, "y");
            double diameter = RequirePositiveNumber(h, "diameter");
            if (diameter <= 0) throw McpException.InvalidArgumentError($"holes[{i}].diameter must be positive.", "Provide a positive hole diameter.");
            double radius = diameter / 2.0;
            var depthToken = h["depth"] ?? throw McpException.InvalidArgumentError($"holes[{i}].depth is required.", "Use a positive depth or the string 'through'.");
            bool through = depthToken.Type == JTokenType.String && depthToken.ToString().Equals("through", StringComparison.OrdinalIgnoreCase);
            double depth = 0;
            if (!through)
            {
                depth = RequirePositiveNumber(h, "depth");
                if (depth > extent + tolerance)
                    throw McpException.InvalidArgumentError(
                        $"holes[{i}].depth ({depth}) exceeds the body's extent along the hole axis ({extent:F3}).",
                        "Use a smaller depth or depth='through'.");
            }

            bool hasCbDia = h["counterbore_diameter"] != null;
            bool hasCbDepth = h["counterbore_depth"] != null;
            if (hasCbDia != hasCbDepth)
                throw McpException.InvalidArgumentError($"holes[{i}] needs both counterbore_diameter and counterbore_depth.", "Provide both counterbore values or omit both.");
            double cbDiameter = 0, cbDepth = 0;
            if (hasCbDia)
            {
                cbDiameter = RequirePositiveNumber(h, "counterbore_diameter");
                cbDepth = RequirePositiveNumber(h, "counterbore_depth");
                if (cbDiameter <= diameter)
                    throw McpException.InvalidArgumentError($"holes[{i}].counterbore_diameter must be larger than diameter.", "Counterbore diameter is the wider seat for the screw head.");
                if (!through && cbDepth >= depth)
                    throw McpException.InvalidArgumentError($"holes[{i}].counterbore_depth must be smaller than depth.", "Use a shallower counterbore or increase the hole depth.");
            }

            double margin = Math.Max(1.0, extent * 0.05);
            Point3d center = plane.PointAt(x, y);
            double pilotHeight = through ? 2 * extent + 2 * margin : depth + margin;
            Point3d pilotStart = center + normal * (through ? extent + margin : margin);
            var pilot = new Cylinder(new Circle(new Plane(pilotStart, -normal), radius), pilotHeight).ToBrep(true, true);
            if (pilot == null || !pilot.IsValid)
                throw McpException.InvalidArgumentError($"holes[{i}] could not build a valid cutting cylinder.", "Check diameter, depth and normal.");
            cutters.Add(pilot);

            if (hasCbDia)
            {
                var seat = new Cylinder(new Circle(new Plane(pilotStart, -normal), cbDiameter / 2.0), cbDepth + margin).ToBrep(true, true);
                if (seat != null && seat.IsValid) cutters.Add(seat);
            }

            holeSummaries.Add(new JObject
            {
                ["index"] = i,
                ["center"] = Serializer.SerializePoint(center),
                ["diameter"] = diameter,
                ["depth"] = through ? "through" : depth,
                ["counterbore_diameter"] = hasCbDia ? cbDiameter : null,
                ["counterbore_depth"] = hasCbDia ? cbDepth : null
            });
        }

        double beforeVolume = VolumeMassProperties.Compute(body)?.Volume ?? 0;
        var results = Brep.CreateBooleanDifference(new[] { body }, cutters.ToArray(), tolerance);
        if (results == null || results.Length == 0)
            throw McpException.InvalidArgumentError(
                "cut_holes boolean difference produced no result.",
                "Check that holes are fully inside the body, normal points outward, and depths do not pass through unintended geometry.");
        var result = results[0];
        result.Faces.ShrinkFaces();
        result.Compact();
        if (result.SolidOrientation == BrepSolidOrientation.Inward) result.Flip();
        if (!result.IsValid || !result.IsSolid)
            throw McpException.InvalidArgumentError(
                "cut_holes produced an invalid or open solid; no changes were written.",
                "Try smaller counterbores or move holes away from edges.");

        bool deleteSources = OptionalBool(parameters, "delete_sources", true);
        string name = OptionalString(parameters, "name");
        var attr = new ObjectAttributes();
        if (!string.IsNullOrEmpty(name)) attr.Name = name;
        var resultId = doc.Objects.AddBrep(result, attr);
        if (deleteSources) doc.Objects.Delete(bodyGuid, true);
        doc.Views.Redraw();

        double afterVolume = VolumeMassProperties.Compute(result)?.Volume ?? 0;
        return new JObject
        {
            ["success"] = true,
            ["id"] = resultId.ToString(),
            ["hole_count"] = holes.Count,
            ["holes"] = holeSummaries,
            ["removed_volume"] = beforeVolume - afterVolume,
            ["volume"] = afterVolume,
            ["is_solid"] = result.IsSolid,
            ["is_valid"] = result.IsValid,
            ["face_count"] = result.Faces.Count,
            ["message"] = $"Cut {holes.Count} hole(s) into {bodyId}"
        };
    }

    private static Point3d ReadPoint3(JToken token, string name)
    {
        var values = token?.ToObject<List<double>>();
        if (values == null || values.Count != 3 || values.Any(v => double.IsNaN(v) || double.IsInfinity(v)))
            throw McpException.InvalidArgumentError($"{name} must be [x, y, z].", "Pass three finite numbers, for example [0,0,1].");
        return new Point3d(values[0], values[1], values[2]);
    }

    private static Vector3d ReadVector3(JToken token, string name)
    {
        var values = token?.ToObject<List<double>>();
        if (values == null || values.Count != 3 || values.Any(v => double.IsNaN(v) || double.IsInfinity(v)))
            throw McpException.InvalidArgumentError($"{name} must be [x, y, z].", "Pass three finite numbers, for example [0,0,1].");
        return new Vector3d(values[0], values[1], values[2]);
    }

    private static double RequireNumber(JObject obj, string name)
    {
        if (obj[name] == null) throw McpException.InvalidArgumentError($"{name} is required.", "Provide a finite number.");
        double value = obj[name]!.ToObject<double>();
        if (double.IsNaN(value) || double.IsInfinity(value))
            throw McpException.InvalidArgumentError($"{name} must be finite.", "Provide a finite number.");
        return value;
    }

    private static double RequirePositiveNumber(JObject obj, string name)
    {
        double value = RequireNumber(obj, name);
        if (value <= 0) throw McpException.InvalidArgumentError($"{name} must be greater than zero.", "Provide a positive number.");
        return value;
    }
}
