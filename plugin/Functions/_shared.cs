using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Display;
using Rhino.DocObjects;
using Rhino.Geometry;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

/// <summary>
/// Helpers shared by several handlers: viewport state and bounding box
/// serialization, framing box padding, parameter presence and lock checks.
/// </summary>
public partial class RhinoMCPFunctions
{
    // The viewport state get_context, capture_viewport, set_camera and zoom_to
    // report. Points use SerializePoint (2 dp); the unit up vector keeps 4 dp so
    // rounding does not bend it.
    private static JObject ViewportState(RhinoViewport viewport)
    {
        var up = viewport.CameraUp;
        return new JObject
        {
            ["viewport_name"] = viewport.Name,
            ["projection"] = viewport.IsParallelProjection ? "parallel" : "perspective",
            ["display_mode"] = viewport.DisplayMode?.EnglishName ?? "",
            ["camera_location"] = Serializer.SerializePoint(viewport.CameraLocation),
            ["camera_target"] = Serializer.SerializePoint(viewport.CameraTarget),
            ["camera_up"] = new JArray { Math.Round(up.X, 4), Math.Round(up.Y, 4), Math.Round(up.Z, 4) },
            ["lens_length"] = Math.Round(viewport.Camera35mmLensLength, 2),
        };
    }

    // A box as {"min": [x, y, z], "max": [x, y, z]} at SerializePoint precision,
    // or null when the box is not valid (for example an empty document).
    private static JObject SerializeMinMax(BoundingBox box)
    {
        if (!box.IsValid) return null;
        return new JObject
        {
            ["min"] = Serializer.SerializePoint(box.Min),
            ["max"] = Serializer.SerializePoint(box.Max),
        };
    }

    // A point or a flat object has a degenerate box, which ZoomBoundingBox and
    // DollyExtents cannot frame. Pad every zero-extent axis by a twentieth of the
    // largest extent, or by one unit on every axis when the box is a single point.
    private static BoundingBox PadForFraming(BoundingBox box)
    {
        var diagonal = box.Diagonal;
        double largest = Math.Max(diagonal.X, Math.Max(diagonal.Y, diagonal.Z));
        double pad = largest < RhinoMath.SqrtEpsilon ? 1.0 : largest * 0.05;
        var padded = box;
        padded.Inflate(
            diagonal.X < RhinoMath.SqrtEpsilon ? pad : 0,
            diagonal.Y < RhinoMath.SqrtEpsilon ? pad : 0,
            diagonal.Z < RhinoMath.SqrtEpsilon ? pad : 0);
        return padded;
    }

    // Present and non-empty: a missing key, null, "" and [] all count as absent.
    private static bool IsGiven(JObject parameters, string name)
    {
        var token = parameters[name];
        if (token == null || token.Type == JTokenType.Null) return false;
        if (token.Type == JTokenType.String) return token.ToString().Length > 0;
        if (token.Type == JTokenType.Array) return token.HasValues;
        return true;
    }

    // Locked as the user sees it: the object itself or the layer it sits on.
    private static bool IsObjectOrLayerLocked(RhinoDoc doc, RhinoObject obj) =>
        obj.IsLocked || doc.Layers[obj.Attributes.LayerIndex].IsLocked;

    // A required [x, y, z] of finite numbers, or invalid_argument.
    private static Vector3d RequireVector(JObject parameters, string name, string command)
    {
        if (parameters[name] is JArray array && array.Count == 3)
        {
            var values = new double[3];
            bool ok = true;
            for (int i = 0; i < 3 && ok; i++)
            {
                var token = array[i];
                ok = token.Type == JTokenType.Integer || token.Type == JTokenType.Float;
                if (ok)
                {
                    values[i] = token.ToObject<double>();
                    ok = RhinoMath.IsValidDouble(values[i]);
                }
            }
            if (ok) return new Vector3d(values[0], values[1], values[2]);
        }
        throw McpException.InvalidArgumentError(
            $"{command} {name} must be [x, y, z] with three finite numbers",
            $"Pass {name} as three numbers in world coordinates, for example [0, 0, 1].");
    }

    // A required finite number, or invalid_argument. Bounds are the caller's.
    private static double RequireNumber(JObject parameters, string name, string command)
    {
        var token = parameters[name];
        if (token != null && (token.Type == JTokenType.Integer || token.Type == JTokenType.Float))
        {
            double value = token.ToObject<double>();
            if (RhinoMath.IsValidDouble(value)) return value;
        }
        throw McpException.InvalidArgumentError(
            $"{command} {name} must be a finite number",
            $"Pass {name} as a number in model units.");
    }

    // A required whole number, or invalid_argument. Bounds are the caller's.
    private static long RequireInteger(JObject parameters, string name, string command)
    {
        var token = parameters[name];
        if (token != null && token.Type == JTokenType.Integer)
            return token.ToObject<long>();
        throw McpException.InvalidArgumentError(
            $"{command} {name} must be a whole number",
            $"Pass {name} as an integer, for example 3.");
    }

    // A required list of one or more distinct object ids, resolved to document
    // objects in the order given. Fails on the first id that is not a GUID
    // (invalid_argument) or not in the document (not_found).
    private static List<RhinoObject> RequireObjects(RhinoDoc doc, JObject parameters, string name, string command)
    {
        if (parameters[name] is not JArray array || array.Count == 0)
            throw McpException.InvalidArgumentError(
                $"{command} {name} must list at least one object id",
                "Pass ids exactly as get_objects returns them.");

        var seen = new HashSet<Guid>();
        var objects = new List<RhinoObject>();
        foreach (var token in array)
        {
            string text = token.Type == JTokenType.String ? token.ToString() : null;
            var id = McpException.ParseGuid(text ?? token.ToString(Newtonsoft.Json.Formatting.None));
            if (!seen.Add(id))
                throw McpException.InvalidArgumentError(
                    $"{command} {name} lists {id} more than once",
                    "List each object id once.");
            objects.Add(doc.Objects.FindId(id) ?? throw McpException.ObjectNotFound(id.ToString()));
        }
        return objects;
    }

    // Takes back the objects a handler added before it failed, so a failed call
    // leaves nothing behind. ignoreModes also removes locked or hidden copies.
    private static void DeleteAdded(RhinoDoc doc, IEnumerable<Guid> ids)
    {
        foreach (var id in ids)
        {
            var added = doc.Objects.FindId(id);
            if (added != null)
                doc.Objects.Delete(added, true, true);
        }
    }

    private static JArray VectorArray(Vector3d vector) =>
        new JArray { vector.X, vector.Y, vector.Z };
}
