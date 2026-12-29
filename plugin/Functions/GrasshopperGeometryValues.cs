using System;
using System.Collections.Generic;
using System.Linq;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Parameters;
using Grasshopper.Kernel.Types;
using Newtonsoft.Json.Linq;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private static bool IsGeometryValueToken(JToken value)
    {
        if (value is JObject obj && obj["kind"] != null) return true;
        if (value is JArray arr) return arr.Any(IsGeometryValueToken);
        return false;
    }

    private static bool IsGeometryParam(IGH_Param param) =>
        param is Param_Curve || param is Param_Brep || param is Param_Mesh || param is Param_Surface;

    /// <summary>
    /// Handles geometry value objects such as {"kind":"rhino_id","id":"..."}.
    /// Returns false only when the value is ordinary scalar data and the target
    /// is not a geometry parameter. All validation happens before removing sources
    /// or mutating PersistentData.
    /// </summary>
    private static bool TrySetGeometryParamValue(IGH_Param param, JToken value)
    {
        bool geometryValue = IsGeometryValueToken(value);
        if (!geometryValue)
        {
            if (IsGeometryParam(param))
            {
                // Allow existing scalar/string behavior? No: geometry params only accept
                // geometry objects/arrays; refuse early with a helpful message.
                throw McpException.InvalidArgumentError(
                    "GH_GEOMETRY_INVALID: geometry parameters require a geometry value such as {\"kind\":\"rhino_id\",\"id\":\"...\"}.",
                    "Pass a Rhino object id (from get_objects) as {\"kind\":\"rhino_id\",\"id\":\"<guid>\"} or an array of such values.");
            }
            return false;
        }
        if (!IsGeometryParam(param))
        {
            throw McpException.InvalidArgumentError(
                $"GH_GEOMETRY_TYPE_MISMATCH: parameter '{param.Name}' ({param.GetType().Name}) is not a Curve/Brep/Mesh/Surface geometry input.",
                "Connect the geometry to a compatible component input, or choose a Curve, Brep, Mesh or Surface parameter.");
        }

        var items = new List<IGH_Goo>();
        foreach (var token in FlattenValueTokens(value))
        {
            if (token is not JObject spec || spec["kind"] == null)
            {
                throw McpException.InvalidArgumentError(
                    "GH_GEOMETRY_INVALID: geometry array entries must be objects with kind and id.",
                    "Use [{\"kind\":\"rhino_id\",\"id\":\"<guid>\"}, ...].");
            }
            string kind = spec["kind"]!.ToString().ToLowerInvariant();
            if (kind != "rhino_id")
            {
                throw McpException.InvalidArgumentError(
                    $"GH_GEOMETRY_INVALID: unsupported geometry value kind '{kind}'.",
                    "This version supports kind='rhino_id'. Use a Rhino object id from get_objects.");
            }
            string idText = spec["id"]?.ToString();
            if (string.IsNullOrWhiteSpace(idText) || !Guid.TryParse(idText, out var guid))
            {
                throw McpException.InvalidArgumentError(
                    "GH_GEOMETRY_OBJECT_NOT_FOUND: rhino_id requires a valid GUID id.",
                    "Pass id exactly as get_objects returns it.");
            }
            var doc = Rhino.RhinoDoc.ActiveDoc;
            if (doc == null)
            {
                throw McpException.InvalidArgumentError(
                    "GH_GEOMETRY_NO_ACTIVE_DOCUMENT: no active Rhino document.",
                    "Open a Rhino document and retry.");
            }
            var obj = doc.Objects.Find(guid);
            if (obj == null)
            {
                throw McpException.InvalidArgumentError(
                    $"GH_GEOMETRY_OBJECT_NOT_FOUND: Rhino object '{idText}' was not found.",
                    "Call get_objects to find a valid object id in the active document.");
            }
            if (obj.Geometry == null || !obj.Geometry.IsValid)
            {
                throw McpException.InvalidArgumentError(
                    $"GH_GEOMETRY_INVALID: Rhino object '{idText}' has invalid geometry.",
                    "Choose a valid Curve, Brep, Mesh or Surface object.");
            }
            items.Add(ConvertGeometryForParam(param, obj.Geometry, idText));
        }

        param.RemoveAllSources();
        var pdProp = param.GetType().GetProperty("PersistentData");
        if (pdProp == null)
        {
            throw McpException.InvalidArgumentError(
                $"GH_GEOMETRY_TYPE_MISMATCH: parameter '{param.Name}' ({param.GetType().FullName}) has no PersistentData store.",
                "Use a standard Curve/Brep/Mesh/Surface geometry parameter.");
        }
        var pd = pdProp.GetValue(param);
        if (pd == null)
        {
            throw McpException.InvalidArgumentError("GH_GEOMETRY_INVALID: parameter data store is unavailable.", "Retry on an active Grasshopper document.");
        }
        pd.GetType().GetMethod("ClearData")?.Invoke(pd, null);
        var append = pd.GetType().GetMethods().FirstOrDefault(m => m.Name == "Append" && m.GetParameters().Length == 1);
        if (append == null)
        {
            throw McpException.InvalidArgumentError("GH_GEOMETRY_INVALID: parameter data store has no append method.", "Use a standard Grasshopper geometry parameter.");
        }
        foreach (var item in items)
        {
            var goo = append.Invoke(pd, new object[] { item });
            if (goo is bool ok && !ok)
                throw McpException.InvalidArgumentError($"GH_GEOMETRY_TYPE_MISMATCH: could not append {item.GetType().Name} to '{param.Name}'.", "Check the target parameter type.");
        }
        return true;
    }

    private static IEnumerable<JToken> FlattenValueTokens(JToken value)
    {
        if (value is JArray arr)
        {
            foreach (var item in arr)
                foreach (var nested in FlattenValueTokens(item))
                    yield return nested;
        }
        else
        {
            yield return value;
        }
    }

    private static IGH_Goo ConvertGeometryForParam(IGH_Param param, GeometryBase geometry, string sourceId)
    {
        switch (param)
        {
            case Param_Curve:
                if (geometry is Curve curve)
                {
                    var dup = curve.DuplicateCurve();
                    dup.Transform(Transform.Identity);
                    return new GH_Curve(dup);
                }
                break;
            case Param_Brep:
                if (geometry is Brep brep) return new GH_Brep(brep.DuplicateBrep());
                if (geometry is Extrusion ext) return new GH_Brep(ext.ToBrep());
                if (geometry is Surface surf) return new GH_Brep(surf.ToBrep());
                break;
            case Param_Surface:
                if (geometry is Surface surface) return new GH_Surface((Surface)surface.Duplicate());
                if (geometry is Brep single && single.Faces.Count == 1) return new GH_Surface(single.Faces[0].DuplicateSurface());
                break;
            case Param_Mesh:
                if (geometry is Mesh mesh) return new GH_Mesh(mesh.DuplicateMesh());
                break;
        }
        throw McpException.InvalidArgumentError(
            $"GH_GEOMETRY_TYPE_MISMATCH: object {sourceId} is {geometry.GetType().Name}, which cannot feed parameter type {param.GetType().Name}.",
            "Pick a compatible Curve/Brep/Mesh/Surface object (a single-face Brep is required for a Surface input).");
    }
}
