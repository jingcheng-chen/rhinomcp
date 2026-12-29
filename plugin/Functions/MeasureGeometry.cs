using System;
using System.Collections.Generic;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Geometry;
using Rhino.Geometry.Intersect;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("measure_geometry", ReadOnly = true)]
    public JObject MeasureGeometry(JObject parameters)
    {
        var rhinoDoc = RhinoDoc.ActiveDoc;
        if (rhinoDoc == null) throw new McpException(McpException.RhinoError, "No active Rhino document.", "Open a document first.");
        string mode = (OptionalString(parameters, "mode") ?? "").ToLowerInvariant();
        double tolerance = rhinoDoc.ModelAbsoluteTolerance;
        var warnings = new JArray();
        var assumptions = new JArray();
        JObject metrics;

        switch (mode)
        {
            case "distance":
                metrics = MeasureGeometryDistance(parameters, tolerance, warnings, assumptions);
                break;
            case "ray":
                metrics = MeasureGeometryRay(parameters, tolerance, warnings, assumptions);
                break;
            case "thickness":
                metrics = MeasureGeometryThickness(parameters, tolerance, warnings, assumptions);
                break;
            case "interference":
                metrics = MeasureGeometryInterference(parameters, tolerance, warnings, assumptions);
                break;
            default:
                throw McpException.InvalidArgumentError(
                    $"Unknown measure_geometry mode '{mode}'.",
                    "Use mode='distance', 'ray', 'thickness' or 'interference'.");
        }

        metrics["mode"] = mode;
        metrics["units"] = rhinoDoc.ModelUnitSystem.ToString();
        metrics["tolerance"] = tolerance;
        metrics["warnings"] = warnings;
        metrics["assumptions"] = assumptions;
        return metrics;
    }

    private static JObject MeasureGeometryDistance(JObject parameters, double tolerance, JArray warnings, JArray assumptions)
    {
        var doc = RhinoDoc.ActiveDoc;
        var result = new JObject();
        if (parameters["point_a"] != null)
        {
            Point3d p = TokenToPoint(parameters["point_a"]);
            var b = LoadMeasurable(parameters["object_b_id"]?.ToString(), out var geometry);
            if (geometry == null) throw McpException.InvalidArgumentError("object_b_id is required for point distance.", "Pass a valid object id.");
            var mesh = ToTrimAwareMesh(geometry, tolerance);
            if (mesh == null)
                throw McpException.InvalidArgumentError("object_b_id must be a Brep or Mesh.", "Use a Brep or Mesh for trim-aware distance.");
            Point3d closest = mesh.ClosestPoint(p);
            result["distance"] = p.DistanceTo(closest);
            result["closest_point"] = Serializer.SerializePoint(closest);
            result["method"] = "mesh-closest-point";
            result["bound"] = "upper";
            result["confidence"] = "high";
            result["samples"] = 1;
            if (geometry is Brep brep) result["point_inside"] = brep.IsPointInside(p, tolerance, true);
            assumptions.Add("Brep/Mesh is tessellated; the value is the closest point on the tessellation.");
            return result;
        }

        var geomA = LoadMeasurable(parameters["object_a_id"]?.ToString(), out var a);
        var geomB = LoadMeasurable(parameters["object_b_id"]?.ToString(), out var bGeom);
        if (geomA == null || geomB == null) throw McpException.InvalidArgumentError("object_a_id and object_b_id are required.", "Pass two object ids, or point_a + object_b_id.");
        var meshA = ToTrimAwareMesh(geomA, tolerance);
        var meshB = ToTrimAwareMesh(geomB, tolerance);
        if (meshA == null || meshB == null) throw McpException.InvalidArgumentError("distance currently supports Brep and Mesh objects.", "Convert curves/points or use point_a.");
        int samples = Math.Max(100, OptionalInt(parameters, "samples", 400));
        var pointsA = SampleMeshPoints(meshA, samples);
        var pointsB = SampleMeshPoints(meshB, samples);
        double best = double.MaxValue;
        Point3d bestA = Point3d.Unset, bestB = Point3d.Unset;
        foreach (var p in pointsA)
        {
            var q = meshB.ClosestPoint(p);
            double d = p.DistanceTo(q);
            if (d < best) { best = d; bestA = p; bestB = q; }
        }
        foreach (var p in pointsB)
        {
            var q = meshA.ClosestPoint(p);
            double d = p.DistanceTo(q);
            if (d < best) { best = d; bestA = q; bestB = p; }
        }
        result["distance"] = best;
        result["closest_point_a"] = Serializer.SerializePoint(bestA);
        result["closest_point_b"] = Serializer.SerializePoint(bestB);
        result["method"] = "trim-aware mesh sampling + closest point";
        result["bound"] = "upper";
        result["confidence"] = "medium";
        result["samples"] = pointsA.Count + pointsB.Count;
        warnings.Add("Distance is an upper bound from tessellated sampling; increase samples for tighter results.");
        assumptions.Add("Brep/Mesh surfaces are tessellated at the current model tolerance.");
        return result;
    }

    private static JObject MeasureGeometryRay(JObject parameters, double tolerance, JArray warnings, JArray assumptions)
    {
        var geometry = LoadMeasurable(parameters["object_id"]?.ToString(), out _);
        if (geometry == null) throw McpException.InvalidArgumentError("object_id is required.", "Pass a Brep or Mesh object id.");
        var mesh = ToTrimAwareMesh(geometry, tolerance);
        if (mesh == null) throw McpException.InvalidArgumentError("Ray measurement supports Brep and Mesh objects.", "Use a Brep or Mesh; trim is respected through tessellation.");
        Point3d origin = TokenToPoint(parameters["origin"]);
        Vector3d direction = TokenToVector(parameters["direction"]);
        if (!direction.Unitize()) throw McpException.InvalidArgumentError("direction must be non-zero.", "Pass a non-zero ray direction vector.");
        double distance = Intersection.MeshRay(mesh, new Ray3d(origin, direction));
        bool hit = distance >= 0;
        var result = new JObject
        {
            ["hit"] = hit,
            ["method"] = "trim-aware mesh ray",
            ["bound"] = "exact_on_mesh",
            ["confidence"] = hit ? "high" : "medium",
            ["samples"] = 1,
            ["mesh_tolerance"] = tolerance
        };
        if (hit)
        {
            Point3d point = origin + direction * distance;
            result["distance"] = distance;
            result["hit_point"] = Serializer.SerializePoint(point);
        }
        assumptions.Add("Brep is converted to a trim-aware mesh before ray casting; holes and trimmed boundaries are respected.");
        return result;
    }

    private static JObject MeasureGeometryThickness(JObject parameters, double tolerance, JArray warnings, JArray assumptions)
    {
        int sampleCount = Math.Max(20, OptionalInt(parameters, "samples", 200));
        var geometry = LoadMeasurable(parameters["object_id"]?.ToString(), out _);
        if (geometry == null) throw McpException.InvalidArgumentError("object_id is required.", "Pass a Brep or Mesh object id.");
        var mesh = ToTrimAwareMesh(geometry, tolerance);
        if (mesh == null) throw McpException.InvalidArgumentError("Thickness supports Brep and Mesh objects.", "Use a Brep or Mesh.");
        if (!mesh.IsClosed)
        {
            warnings.Add("Mesh is open; thickness samples may be missing or biased.");
        }
        var points = SampleMeshPoints(mesh, sampleCount, out var normals);
        var distances = new List<double>();
        for (int i = 0; i < points.Count; i++)
        {
            Vector3d inward = -normals[i];
            Point3d start = points[i] + inward * Math.Max(tolerance * 2, 1e-5);
            double d = Intersection.MeshRay(mesh, new Ray3d(start, inward));
            if (d > tolerance) distances.Add(d);
        }
        var result = new JObject
        {
            ["method"] = "area-sampled normal ray",
            ["bound"] = "sampled_minimum",
            ["confidence"] = distances.Count > sampleCount * 0.5 ? "medium" : "low",
            ["samples"] = distances.Count,
            ["requested_samples"] = sampleCount
        };
        if (distances.Count == 0)
        {
            warnings.Add("No inward ray hits were found; thickness could not be sampled.");
            result["min"] = null;
        }
        else
        {
            distances.Sort();
            result["min"] = distances[0];
            result["p10"] = distances[(int)Math.Floor(distances.Count * 0.10)];
            result["median"] = distances[distances.Count / 2];
            result["max"] = distances[distances.Count - 1];
        }
        warnings.Add("Thickness is a sampled minimum, not a global proof; increase samples for coverage.");
        assumptions.Add("Normals are mesh face normals; Breps are tessellated at model tolerance.");
        return result;
    }

    private static JObject MeasureGeometryInterference(JObject parameters, double tolerance, JArray warnings, JArray assumptions)
    {
        var geomA = LoadMeasurable(parameters["object_a_id"]?.ToString(), out _);
        var geomB = LoadMeasurable(parameters["object_b_id"]?.ToString(), out _);
        if (geomA is Extrusion extA) geomA = extA.ToBrep();
        if (geomB is Extrusion extB) geomB = extB.ToBrep();
        if (geomA is not Brep brepA || geomB is not Brep brepB)
            throw McpException.InvalidArgumentError("interference requires two closed Brep/Extrusion solids.", "Pass two closed solid object ids.");
        if (!brepA.IsSolid || !brepB.IsSolid)
            throw McpException.InvalidArgumentError("interference requires closed Brep solids.", "Use two valid closed Brep objects.");
        var intersections = Brep.CreateBooleanIntersection(new[] { brepA }, new[] { brepB }, tolerance);
        double volume = 0;
        bool exact = intersections != null;
        if (intersections != null)
        {
            foreach (var intersection in intersections)
            {
                var vmp = VolumeMassProperties.Compute(intersection);
                if (vmp != null) volume += Math.Abs(vmp.Volume);
            }
        }
        else
        {
            warnings.Add("Brep boolean intersection failed; reporting bounding-box fallback only.");
            var overlap = BoundingBox.Intersection(brepA.GetBoundingBox(true), brepB.GetBoundingBox(true));
            var resultFallback = new JObject
            {
                ["method"] = "bbox-fallback",
                ["bound"] = "lower",
                ["confidence"] = "low",
                ["samples"] = 0,
                ["bbox_overlap"] = overlap.IsValid,
                ["interference_volume"] = null,
                ["penetration_depth"] = null
            };
            assumptions.Add("Boolean intersection failed; bbox overlap is only a coarse indicator.");
            return resultFallback;
        }
        var result = new JObject
        {
            ["method"] = "brep-boolean-intersection",
            ["bound"] = "exact",
            ["confidence"] = "high",
            ["samples"] = 1,
            ["interference_volume"] = volume,
            ["penetration_depth"] = null
        };
        assumptions.Add("Volume is computed from the boolean intersection solid.");
        if (volume == 0) warnings.Add("No overlapping volume was found between the two solids.");
        return result;
    }

    private static GeometryBase LoadMeasurable(string id, out GeometryBase geometry)
    {
        geometry = null;
        if (string.IsNullOrWhiteSpace(id) || !Guid.TryParse(id, out var guid)) return null;
        var obj = RhinoDoc.ActiveDoc?.Objects.Find(guid);
        if (obj == null) return null;
        geometry = obj.Geometry;
        return geometry;
    }

    private static Mesh ToTrimAwareMesh(GeometryBase geometry, double tolerance)
    {
        if (geometry is Mesh mesh) return mesh;
        if (geometry is Extrusion extrusion) geometry = extrusion.ToBrep();
        if (geometry is Brep brep)
        {
            var mp = new MeshingParameters
            {
                Tolerance = Math.Max(tolerance * 2, 0.001),
                RelativeTolerance = 0.1,
                MinimumEdgeLength = Math.Max(tolerance, 0.001),
                GridMinCount = 16,
                GridMaxCount = 64,
                RefineGrid = true,
                SimplePlanes = true
            };
            var meshes = Mesh.CreateFromBrep(brep, mp);
            if (meshes == null || meshes.Length == 0) return null;
            var combined = new Mesh();
            foreach (var m in meshes) combined.Append(m);
            combined.Normals.ComputeNormals();
            return combined;
        }
        return null;
    }

    private static List<Point3d> SampleMeshPoints(Mesh mesh, int count)
    {
        var points = SampleMeshPoints(mesh, count, out var _);
        return points;
    }

    private static List<Point3d> SampleMeshPoints(Mesh mesh, int count, out List<Vector3d> normals)
    {
        var points = new List<Point3d>();
        normals = new List<Vector3d>();
        if (mesh == null || mesh.Faces.Count == 0) return points;
        var areas = new List<double>();
        double total = 0;
        for (int i = 0; i < mesh.Faces.Count; i++)
        {
            double area = MeshFaceArea(mesh, i);
            areas.Add(area); total += area;
        }
        if (total <= 0) return points;
        var rng = new Random(12345);
        for (int n = 0; n < count; n++)
        {
            double pick = rng.NextDouble() * total;
            int faceIndex = 0;
            while (faceIndex < areas.Count - 1 && pick > areas[faceIndex]) { pick -= areas[faceIndex]; faceIndex++; }
            var face = mesh.Faces[faceIndex];
            double r1 = Math.Sqrt(rng.NextDouble()), r2 = rng.NextDouble();
            double w0 = 1 - r1, w1 = r1 * (1 - r2), w2 = r1 * r2;
            Point3d p0 = mesh.Vertices.Point3dAt(face.A), p1 = mesh.Vertices.Point3dAt(face.B), p2 = mesh.Vertices.Point3dAt(face.C);
            if (face.IsQuad)
            {
                Point3d p3 = mesh.Vertices.Point3dAt(face.D);
                points.Add(new Point3d(
                    w0 * p0.X + w1 * p1.X + w2 * p2.X + (1 - w0 - w1 - w2) * p3.X,
                    w0 * p0.Y + w1 * p1.Y + w2 * p2.Y + (1 - w0 - w1 - w2) * p3.Y,
                    w0 * p0.Z + w1 * p1.Z + w2 * p2.Z + (1 - w0 - w1 - w2) * p3.Z));
            }
            else
            {
                points.Add(new Point3d(w0 * p0.X + w1 * p1.X + w2 * p2.X, w0 * p0.Y + w1 * p1.Y + w2 * p2.Y, w0 * p0.Z + w1 * p1.Z + w2 * p2.Z));
            }
            Vector3d nrm = mesh.FaceNormals[faceIndex];
            normals.Add(nrm.IsValid ? nrm : mesh.Normals[face.A]);
        }
        return points;
    }

    private static double MeshFaceArea(Mesh mesh, int i)
    {
        var face = mesh.Faces[i];
        Point3d p0 = mesh.Vertices.Point3dAt(face.A), p1 = mesh.Vertices.Point3dAt(face.B), p2 = mesh.Vertices.Point3dAt(face.C);
        double area = 0.5 * Vector3d.CrossProduct(p1 - p0, p2 - p0).Length;
        if (face.IsQuad)
        {
            Point3d p3 = mesh.Vertices.Point3dAt(face.D);
            area += 0.5 * Vector3d.CrossProduct(p2 - p0, p3 - p0).Length;
        }
        return area;
    }
}
