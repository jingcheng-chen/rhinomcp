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
    [McpCommand("get_document_summary", ReadOnly = true)]
    public JObject GetDocumentSummary(JObject parameters)
    {
        RhinoApp.WriteLine("Getting document summary...");
        var doc = RhinoDoc.ActiveDoc;

        var metaData = new JObject
        {
            ["name"] = doc.Name,
            ["date_created"] = doc.DateCreated,
            ["date_modified"] = doc.DateLastEdited,
            ["tolerance"] = doc.ModelAbsoluteTolerance,
            ["angle_tolerance"] = doc.ModelAngleToleranceDegrees,
            ["path"] = doc.Path,
            ["units"] = doc.ModelUnitSystem.ToString(),
        };

        // Count objects by type and layer
        var typeCounts = new Dictionary<string, int>();
        var layerCounts = new Dictionary<int, int>(); // Use layer index for counting
        BoundingBox modelBbox = BoundingBox.Empty;
        // Count active objects from this same enumeration so object_count always
        // matches objects_by_type. RhinoObjectTable.Count is avoided: it also
        // counts objects deleted but still undoable, which over-reports.
        bool includeHidden = parameters["include_hidden"]?.ToObject<bool>() ?? false;
        var allObjects = AllObjects(doc);
        var visibleObjects = allObjects.Where(o => !IsEffectivelyHidden(doc, o)).ToList();
        var objects = includeHidden ? allObjects : visibleObjects;
        int objectCount = 0;

        foreach (var obj in objects)
        {
            objectCount++;

            // Count by type
            string objType = GetNormalizedType(obj);
            if (!typeCounts.ContainsKey(objType))
                typeCounts[objType] = 0;
            typeCounts[objType]++;

            // Count by layer index
            int layerIndex = obj.Attributes.LayerIndex;
            if (!layerCounts.ContainsKey(layerIndex))
                layerCounts[layerIndex] = 0;
            layerCounts[layerIndex]++;

            // Update model bounding box
            BoundingBox objBbox = obj.Geometry.GetBoundingBox(true);
            modelBbox.Union(objBbox);
        }

        // Build type counts JSON (sorted by count descending)
        var typeCountsJson = new JObject();
        foreach (var kvp in typeCounts.OrderByDescending(x => x.Value))
        {
            typeCountsJson[kvp.Key] = kvp.Value;
        }

        // Layer counts keyed by full path, and by short name for older clients.
        // Short names repeat in nested trees (2D::Ground Floor::Walls and
        // 3D::First Floor::Walls are both "Walls"); keyed by name alone each
        // entry overwrote the last and the smallest count won (issue #91). The
        // short-name field now sums such layers.
        var layerPathCountsJson = new JObject();
        var layerNameCounts = new Dictionary<string, int>();
        foreach (var kvp in layerCounts.OrderByDescending(x => x.Value))
        {
            var layer = doc.Layers[kvp.Key];
            layerPathCountsJson[layer.FullPath ?? layer.Name] = kvp.Value;
            layerNameCounts.TryGetValue(layer.Name, out int sum);
            layerNameCounts[layer.Name] = sum + kvp.Value;
        }
        var layerCountsJson = new JObject();
        foreach (var kvp in layerNameCounts.OrderByDescending(x => x.Value))
        {
            layerCountsJson[kvp.Key] = kvp.Value;
        }

        // Build layer hierarchy
        var layerHierarchy = BuildLayerHierarchy(doc, layerCounts);

        var result = new JObject
        {
            ["meta_data"] = metaData,
            ["object_count"] = objectCount,
            ["include_hidden"] = includeHidden,
            ["visible_object_count"] = visibleObjects.Count,
            ["hidden_object_count"] = allObjects.Count - visibleObjects.Count,
            ["objects_by_type"] = typeCountsJson,
            ["objects_by_layer"] = layerCountsJson,
            ["objects_by_layer_path"] = layerPathCountsJson,
            ["model_bounding_box"] = modelBbox.IsValid ? Serializer.SerializeBBox(modelBbox) : null,
            ["layer_count"] = doc.Layers.Count,
            ["layer_hierarchy"] = layerHierarchy
        };

        RhinoApp.WriteLine($"Document summary collected: {objectCount} objects");
        return result;
    }

    private string GetNormalizedType(RhinoObject obj) => GetNormalizedType(obj.Geometry, obj.ObjectType);

    // The same vocabulary for geometry that is not in a document, such as the
    // objects of a .3dm archive read back from disk.
    private string GetNormalizedType(Rhino.Geometry.GeometryBase geometry) =>
        GetNormalizedType(geometry, geometry.ObjectType);

    private static string GetNormalizedType(Rhino.Geometry.GeometryBase geometry, ObjectType objectType)
    {
        if (geometry is Rhino.Geometry.Point) return "POINT";
        if (geometry is Rhino.Geometry.LineCurve) return "LINE";
        if (geometry is Rhino.Geometry.PolylineCurve) return "POLYLINE";
        if (geometry is Rhino.Geometry.ArcCurve arc)
        {
            if (arc.Arc.IsCircle) return "CIRCLE";
            return "ARC";
        }
        if (geometry is Rhino.Geometry.Curve) return "CURVE";
        if (geometry is Rhino.Geometry.Extrusion) return "EXTRUSION";
        if (geometry is Rhino.Geometry.Brep) return "BREP";
        if (geometry is Rhino.Geometry.Surface) return "SURFACE";
        if (geometry is Rhino.Geometry.Mesh) return "MESH";
        return objectType.ToString().ToUpper();
    }

    private JArray BuildLayerHierarchy(RhinoDoc doc, Dictionary<int, int> layerCounts)
    {
        var rootLayers = new JArray();
        var layerDict = new Dictionary<Guid, JObject>();

        // First pass: create all layer nodes
        foreach (var layer in doc.Layers)
        {
            if (layer.IsDeleted) continue;

            int count = layerCounts.ContainsKey(layer.Index) ? layerCounts[layer.Index] : 0;

            var layerNode = new JObject
            {
                ["id"] = layer.Id.ToString(),
                ["name"] = layer.Name,
                ["full_path"] = layer.FullPath,
                ["color"] = Serializer.SerializeColor(layer.Color),
                ["visible"] = layer.IsVisible,
                ["locked"] = layer.IsLocked,
                ["object_count"] = count,
                ["parent_id"] = layer.ParentLayerId == Guid.Empty ? null : layer.ParentLayerId.ToString(),
                ["children"] = new JArray()
            };

            layerDict[layer.Id] = layerNode;
        }

        // Second pass: build hierarchy
        foreach (var layer in doc.Layers)
        {
            if (layer.IsDeleted) continue;

            if (layer.ParentLayerId == Guid.Empty)
            {
                rootLayers.Add(layerDict[layer.Id]);
            }
            else if (layerDict.ContainsKey(layer.ParentLayerId))
            {
                ((JArray)layerDict[layer.ParentLayerId]["children"]).Add(layerDict[layer.Id]);
            }
        }

        return rootLayers;
    }
}
