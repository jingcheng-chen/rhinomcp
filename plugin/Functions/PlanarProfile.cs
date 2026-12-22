using System;
using System.Collections.Generic;
using System.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;
using Rhino.Geometry.Intersect;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// One outer loop and its holes, checked and built into a single planar
    /// Brep face. Owns copies of the boundary curves and the face; the document
    /// objects they came from are never touched.
    /// </summary>
    private sealed class PlanarProfile : IDisposable
    {
        public List<Curve> Curves { get; } = new List<Curve>();
        public Plane Plane { get; set; }
        public Brep Region { get; set; }
        public int OuterLoopCount { get; set; }
        public int InnerLoopCount { get; set; }
        internal Brep[] Built { get; set; }

        public BrepFace Face => Region.Faces[0];

        public void Dispose()
        {
            if (Built != null)
            {
                foreach (var brep in Built)
                    brep?.Dispose();
            }
            foreach (var curve in Curves)
                curve.Dispose();
        }
    }

    /// <summary>
    /// Loads the outer and inner boundary curves and returns them as one
    /// validated planar face. Every curve must be a valid, closed, planar,
    /// non-self-intersecting curve; inner curves must be coplanar with the
    /// outer one, strictly inside it, and pairwise disjoint and nonnested.
    /// Throws before anything is added to the document.
    /// </summary>
    private static PlanarProfile BuildPlanarProfile(
        RhinoDoc doc, string outerText, List<string> innerTexts, string commandName)
    {
        var tolerance = doc.ModelAbsoluteTolerance;

        if (!Guid.TryParse(outerText, out var outerId))
            throw new ArgumentException($"{commandName} requires a valid outer_curve_id GUID");

        var ids = new List<Guid> { outerId };
        foreach (var text in innerTexts)
        {
            if (!Guid.TryParse(text, out var id))
                throw new ArgumentException($"Invalid inner curve GUID '{text}'");
            ids.Add(id);
        }

        if (ids.Distinct().Count() != ids.Count)
            throw new ArgumentException("Outer and inner curve IDs must all be distinct");

        var profile = new PlanarProfile();
        var curves = profile.Curves;
        try
        {
            for (var index = 0; index < ids.Count; index++)
            {
                var role = index == 0 ? "outer" : $"inner {index}";
                var obj = doc.Objects.Find(ids[index]);
                if (obj == null)
                    throw new InvalidOperationException($"{role} curve object {ids[index]} was not found");
                if (obj.Geometry is not Curve source)
                    throw new InvalidOperationException($"Object {ids[index]} is not a curve");

                var curve = source.DuplicateCurve();
                if (curve == null)
                    throw new InvalidOperationException($"Could not duplicate {role} curve {ids[index]}");
                curves.Add(curve);

                if (!curve.IsValid)
                    throw new InvalidOperationException($"{role} curve {ids[index]} has invalid geometry");
                if (!curve.IsClosed)
                    throw new InvalidOperationException($"{role} curve {ids[index]} must be closed");
                if (!curve.TryGetPlane(out _, tolerance))
                    throw new InvalidOperationException($"{role} curve {ids[index]} must be planar");
                var selfEvents = Intersection.CurveSelf(curve, tolerance);
                if (selfEvents != null && selfEvents.Count > 0)
                    throw new InvalidOperationException($"{role} curve {ids[index]} self-intersects");
            }

            var outer = curves[0];
            if (!outer.TryGetPlane(out var plane, tolerance))
                throw new InvalidOperationException("Outer curve must define a plane");
            profile.Plane = plane;

            for (var index = 1; index < curves.Count; index++)
            {
                if (!curves[index].IsInPlane(plane, tolerance))
                {
                    throw new InvalidOperationException(
                        $"Inner curve {innerTexts[index - 1]} is not coplanar with the outer curve");
                }

                var boundaryEvents = Intersection.CurveCurve(
                    curves[index], outer, tolerance, tolerance);
                if (boundaryEvents != null && boundaryEvents.Count > 0)
                    throw new InvalidOperationException(
                        $"Inner curve {innerTexts[index - 1]} crosses or touches the outer curve");

                var relation = Curve.PlanarClosedCurveRelationship(
                    curves[index], outer, plane, tolerance);
                if (relation != RegionContainment.AInsideB)
                    throw new InvalidOperationException(
                        $"Inner curve {innerTexts[index - 1]} must be strictly inside the outer curve");
            }

            for (var first = 1; first < curves.Count; first++)
            {
                for (var second = first + 1; second < curves.Count; second++)
                {
                    var events = Intersection.CurveCurve(
                        curves[first], curves[second], tolerance, tolerance);
                    if (events != null && events.Count > 0)
                        throw new InvalidOperationException(
                            "Inner curves must not cross or touch each other");

                    var relation = Curve.PlanarClosedCurveRelationship(
                        curves[first], curves[second], plane, tolerance);
                    if (relation != RegionContainment.Disjoint)
                        throw new InvalidOperationException(
                            "Inner curves must be pairwise disjoint and nonnested");
                }
            }

            profile.Built = Brep.CreatePlanarBreps(curves, tolerance);
            if (profile.Built == null || profile.Built.Length != 1)
                throw new InvalidOperationException(
                    "Planar-region construction did not produce exactly one Brep");

            var region = profile.Built[0];
            profile.Region = region;
            profile.OuterLoopCount = region.Loops.Count(loop => loop.LoopType == BrepLoopType.Outer);
            profile.InnerLoopCount = region.Loops.Count(loop => loop.LoopType == BrepLoopType.Inner);
            if (!region.IsValid || region.IsSolid || region.Faces.Count != 1
                || !region.Faces[0].IsPlanar(tolerance)
                || profile.OuterLoopCount != 1 || profile.InnerLoopCount != innerTexts.Count
                || region.Loops.Count != innerTexts.Count + 1)
            {
                throw new InvalidOperationException(
                    "Planar-region construction produced invalid or unexpected topology");
            }

            return profile;
        }
        catch
        {
            profile.Dispose();
            throw;
        }
    }
}
