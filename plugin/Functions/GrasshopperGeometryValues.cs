using System.Collections.Generic;
using System.Linq;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Parameters;
using Grasshopper.Kernel.Types;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.Geometry;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private const string GhGeometryValueGuidance =
        "Pass a Rhino object id from get_objects as {\"kind\": \"rhino_id\", \"id\": \"<guid>\"}, or a list of them.";

    private static bool IsGeometryParam(IGH_Param param) =>
        param is Param_Curve or Param_Brep or Param_Surface or Param_Mesh or Param_Geometry;

    private static bool IsGeometryValueToken(JToken value) =>
        value is JObject obj ? obj["kind"] != null : value is JArray items && items.Any(IsGeometryValueToken);

    /// <summary>
    /// Copies Rhino objects into a geometry input, given as
    /// {"kind": "rhino_id", "id": "..."} or a list of those. Returns false when
    /// neither the value nor the input is geometry. Everything is read and
    /// converted first, so a refused value leaves the input and its wires alone.
    /// </summary>
    private static bool TrySetGeometryParamValue(IGH_Param param, JToken value)
    {
        bool geometryParam = IsGeometryParam(param);
        if (!IsGeometryValueToken(value))
        {
            if (geometryParam)
            {
                throw McpException.InvalidArgumentError(
                    $"'{param.Name}' takes geometry, not a plain value.", GhGeometryValueGuidance);
            }
            return false;
        }
        if (!geometryParam)
        {
            throw McpException.InvalidArgumentError(
                $"'{param.Name}' ({SafeParamTypeName(param)}) takes no Rhino object.",
                "Rhino objects go into Curve, Brep, Surface, Mesh and Geometry inputs. Put the object in a floating " +
                "parameter of one of those types and wire it from there.");
        }

        var geometry = (value is JArray list ? list : new JArray { value.DeepClone() }).Select(RhinoGeometryFromToken).ToList();
        switch (param)
        {
            case Param_Curve curves:
                SetPersistentItems(curves, geometry.Select(g => new GH_Curve(ConvertRhinoGeometry<Curve>(param, g))));
                break;
            case Param_Brep breps:
                SetPersistentItems(breps, geometry.Select(g => new GH_Brep(ConvertRhinoGeometry<Brep>(param, g))));
                break;
            case Param_Surface surfaces:
                SetPersistentItems(surfaces, geometry.Select(g => new GH_Surface(SingleFaceBrep(param, g))));
                break;
            case Param_Mesh meshes:
                SetPersistentItems(meshes, geometry.Select(g => new GH_Mesh(ConvertRhinoGeometry<Mesh>(param, g))));
                break;
            case Param_Geometry any:
                SetPersistentItems(any, geometry.Select(g => GH_Convert.ToGeometricGoo(g) ?? throw WrongGeometry(param, g)));
                break;
        }
        return true;
    }

    private static void SetPersistentItems<T>(GH_PersistentParam<T> param, IEnumerable<T> items) where T : class, IGH_Goo
    {
        var converted = items.ToList();
        param.RemoveAllSources();
        param.PersistentData.ClearData();
        converted.ForEach(item => param.PersistentData.Append(item));
    }

    /// <summary>A copy of the Rhino object's geometry; Grasshopper keeps it without a link to the object.</summary>
    private static GeometryBase RhinoGeometryFromToken(JToken token)
    {
        string kind = (token as JObject)?["kind"]?.ToString();
        if (kind != "rhino_id")
        {
            throw McpException.InvalidArgumentError(
                kind == null ? "Every geometry value needs kind and id." : $"Unknown geometry value kind '{kind}'.",
                GhGeometryValueGuidance);
        }
        var id = McpException.ParseGuid(token["id"]?.ToString());
        var geometry = RhinoDoc.ActiveDoc.Objects.FindId(id)?.Geometry ?? throw McpException.ObjectNotFound(id.ToString());
        return geometry.Duplicate();
    }

    private static T ConvertRhinoGeometry<T>(IGH_Param param, GeometryBase geometry) where T : GeometryBase
    {
        if (geometry is T same) return same;
        if (typeof(T) == typeof(Brep) && geometry is Surface surface)
        {
            // Extrusion derives from Surface; its own ToBrep keeps the caps.
            var brep = surface is Extrusion extrusion ? extrusion.ToBrep() : surface.ToBrep();
            if (brep != null) return (T)(GeometryBase)brep;
        }
        throw WrongGeometry(param, geometry);
    }

    /// <summary>A Grasshopper surface is a one-face Brep, which is what keeps a trimmed face trimmed.</summary>
    private static Brep SingleFaceBrep(IGH_Param param, GeometryBase geometry)
    {
        var brep = ConvertRhinoGeometry<Brep>(param, geometry);
        if (brep.Faces.Count == 1) return brep;
        throw McpException.InvalidArgumentError(
            $"'{param.Name}' takes one surface, and the object has {brep.Faces.Count} faces.",
            "Use a Brep input for a polysurface, or explode the object and pass one face.");
    }

    private static McpException WrongGeometry(IGH_Param param, GeometryBase geometry) =>
        McpException.InvalidArgumentError(
            $"'{param.Name}' ({SafeParamTypeName(param)}) cannot take a {geometry.ObjectType}.",
            "Pick an object of the input's type, or a component input that takes this geometry.");
}
