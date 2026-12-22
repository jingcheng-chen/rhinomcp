using System;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;
using Rhino.Geometry.Intersect;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private const int ContourCurvesMaxPlanes = 200;

    /// <summary>
    /// Cuts surfaces, polysurfaces and extrusions with a stack of parallel
    /// planes and adds the cuts to the document as curves on each source's
    /// layer. Plane k passes through origin + k × spacing × unit normal. A plane
    /// that misses a source is reported with no curves, not as an error. Every
    /// cut is computed before the first curve is added.
    /// </summary>
    [McpCommand("contour_curves")]
    public JObject ContourCurves(JObject parameters)
    {
        const string command = "contour_curves";
        var doc = RhinoDoc.ActiveDoc;
        var tolerance = doc.ModelAbsoluteTolerance;

        var origin = new Point3d(RequireVector(parameters, "origin", command));
        var normal = RequireVector(parameters, "normal", command);
        if (!normal.Unitize())
            throw McpException.InvalidArgumentError(
                $"{command} normal must not be a zero vector",
                "Pass the direction the planes are stacked along, for example [0, 0, 1] for horizontal cuts.");

        double spacing = RequireNumber(parameters, "spacing", command);
        if (spacing <= 0)
            throw McpException.InvalidArgumentError(
                $"{command} spacing must be positive, got {spacing}",
                "Pass the distance between neighbouring planes in model units; reverse normal to stack the other way.");

        long count = RequireInteger(parameters, "count", command);
        if (count < 1 || count > ContourCurvesMaxPlanes)
            throw McpException.InvalidArgumentError(
                $"{command} count must be between 1 and {ContourCurvesMaxPlanes}, got {count}",
                $"count is the number of planes; split a taller stack into calls of at most {ContourCurvesMaxPlanes} planes.");

        var sources = RequireObjects(doc, parameters, "object_ids", command);

        var planned = new List<(RhinoObject source, List<Curve[]> planes)>();
        var ownedBreps = new List<Brep>();
        var addedIds = new List<Guid>();
        try
        {
            foreach (var source in sources)
            {
                var brep = GetBrepFromObject(source);
                if (brep == null)
                    throw McpException.InvalidArgumentError(
                        $"{command} cannot cut object {source.Id}: it is not a surface, polysurface or extrusion",
                        "Pass surfaces, polysurfaces or extrusions; use get_objects to check each object's type.");
                if (!ReferenceEquals(brep, source.Geometry))
                    ownedBreps.Add(brep);

                var planes = new List<Curve[]>();
                for (int index = 0; index < count; index++)
                {
                    var plane = new Plane(origin + normal * (index * spacing), normal);
                    // True with no curves is a clean miss; false is a failed cut,
                    // which must not be reported as a miss.
                    if (!Intersection.BrepPlane(brep, plane, tolerance, out Curve[] fragments, out _))
                        throw new McpException(
                            McpException.RhinoError,
                            $"{command} could not cut object {source.Id} at plane {index}",
                            "Nothing was added. Check the object with analyze_objects, then retry.");
                    planes.Add(JoinContourFragments(fragments, tolerance, source.Id, index, command));
                }
                planned.Add((source, planes));
            }

            var contours = new JArray();
            int curveCount = 0;
            foreach (var (source, planes) in planned)
            {
                var attributes = new ObjectAttributes { LayerIndex = source.Attributes.LayerIndex };
                var planeResults = new JArray();
                for (int index = 0; index < planes.Count; index++)
                {
                    var curveIds = new JArray();
                    int closed = 0;
                    int open = 0;
                    foreach (var curve in planes[index])
                    {
                        var id = doc.Objects.AddCurve(curve, attributes);
                        if (id == Guid.Empty)
                            throw new McpException(
                                McpException.RhinoError,
                                $"{command} could not add a contour of object {source.Id} at plane {index}",
                                "Nothing was added. Retry once.");
                        addedIds.Add(id);
                        curveIds.Add(id.ToString());
                        if (curve.IsClosed) closed++; else open++;
                    }
                    curveCount += curveIds.Count;
                    planeResults.Add(new JObject
                    {
                        ["index"] = index,
                        ["offset"] = index * spacing,
                        ["curve_ids"] = curveIds,
                        ["closed_count"] = closed,
                        ["open_count"] = open
                    });
                }
                contours.Add(new JObject
                {
                    ["source_id"] = source.Id.ToString(),
                    ["planes"] = planeResults
                });
            }

            doc.Views.Redraw();
            return new JObject
            {
                ["normal"] = VectorArray(normal),
                ["spacing"] = spacing,
                ["count"] = count,
                ["curve_count"] = curveCount,
                ["contours"] = contours,
                ["message"] = $"Added {curveCount} contour curve(s) from {sources.Count} object(s) at {count} plane(s)"
            };
        }
        catch
        {
            DeleteAdded(doc, addedIds);
            throw;
        }
        finally
        {
            foreach (var (_, planes) in planned)
                foreach (var curves in planes)
                    foreach (var curve in curves)
                        curve.Dispose();
            foreach (var brep in ownedBreps)
                brep.Dispose();
        }
    }

    // BrepPlane returns one fragment per face it crosses, and a plane lying on
    // a face returns that face's boundary in open pieces. Joining at the model
    // tolerance turns those into the whole loops a caller expects. A plane that
    // misses the object gives an empty (or null) array, which stays empty.
    private static Curve[] JoinContourFragments(
        Curve[] fragments, double tolerance, Guid sourceId, int planeIndex, string command)
    {
        if (fragments == null || fragments.Length == 0)
            return Array.Empty<Curve>();

        var joined = Curve.JoinCurves(fragments, tolerance);
        if (joined == null || joined.Length == 0)
            joined = fragments;

        foreach (var curve in joined)
        {
            if (curve == null || !curve.IsValid)
                throw new McpException(
                    McpException.RhinoError,
                    $"{command} got an invalid contour from object {sourceId} at plane {planeIndex}",
                    "Nothing was added. Check the object with analyze_objects, or leave this plane out.");
        }
        return joined;
    }
}
