using System;
using System.Linq;
using System.Drawing;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Modifies an existing object in the Rhino document.
    /// </summary>
    /// <param name="parameters">
    /// JSON object containing:
    /// - id: GUID of the object to modify (required if name not provided)
    /// - name: Name of the object to modify (required if id not provided)
    /// - new_name: Optional new name for the object
    /// - new_color: Optional [r, g, b] color array (0-255)
    /// - translation: Optional [x, y, z] translation vector
    /// - rotation: Optional [x, y, z] rotation in radians (applied around object center)
    /// - scale: Optional [x, y, z] scale factors (applied from bounding box min)
    /// </param>
    /// <returns>JSON object with updated object info</returns>
    /// <exception cref="InvalidOperationException">Thrown when object is not found</exception>
    [McpCommand("modify_object")]
    public JObject ModifyObject(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        var obj = getObjectByIdOrName(parameters);
        var geometry = obj.Geometry;
        var xform = Transform.Identity;

        // Handle different modifications based on parameters
        bool attributesModified = false;
        bool geometryModified = false;

        // Change name if provided
        if (parameters["new_name"] != null)
        {
            string name = parameters["new_name"].ToString();
            obj.Attributes.Name = name;
            attributesModified = true;
        }

        // Change color if provided
        if (parameters["new_color"] != null)
        {
            int[] color = parameters["new_color"]?.ToObject<int[]>() ?? new[] { 0, 0, 0 };
            obj.Attributes.ObjectColor = Color.FromArgb(color[0], color[1], color[2]);
            obj.Attributes.ColorSource = ObjectColorSource.ColorFromObject;
            attributesModified = true;
        }

        // Visibility changes use the object table directly; never change layer visibility.
        if (parameters["visible"] != null)
        {
            bool makeVisible = parameters["visible"]!.ToObject<bool>();
            var layer = doc.Layers[obj.Attributes.LayerIndex];
            bool layerHidden = IsLayerChainHidden(doc, layer);
            if (makeVisible && layerHidden)
            {
                throw new McpException(
                    McpException.InvalidArgument,
                    $"hidden_by_layer: object '{obj.Id}' is hidden because layer '{layer.FullPath}' is hidden.",
                    "Show the layer explicitly first, or choose an object on a visible layer.");
            }
            if (makeVisible && obj.IsLocked)
            {
                throw new McpException(
                    McpException.RhinoError,
                    $"Object '{obj.Id}' is locked and cannot be shown.",
                    "Unlock the object first, then set visible=true.");
            }
            bool wasHidden = obj.IsHidden;
            if (makeVisible)
                doc.Objects.Show(obj.Id, true);
            else
                doc.Objects.Hide(obj.Id, true);
            obj = doc.Objects.FindId(obj.Id) ?? obj;
            attributesModified = false;
            // Even when already in the requested state, report the verified visibility below.
            if (wasHidden == makeVisible && !obj.IsHidden == makeVisible)
            {
                // no-op readback; state is already consistent
            }
        }

        if (parameters["layer"] != null || parameters["new_layer"] != null)
        {
            string layerName = (parameters["layer"] ?? parameters["new_layer"])!.ToString();
            var matches = doc.Layers.Where(l => !l.IsDeleted && (string.Equals(l.FullPath, layerName, StringComparison.OrdinalIgnoreCase) || string.Equals(l.Name, layerName, StringComparison.OrdinalIgnoreCase))).ToList();
            if (matches.Count == 0)
                throw new McpException(McpException.NotFound, $"Layer '{layerName}' not found.", "Create the layer first or pass its full path.");
            if (matches.Count > 1)
                throw new McpException(McpException.InvalidArgument, $"Layer '{layerName}' is ambiguous; pass the full path.", "Use get_document_summary to list full layer paths.");
            if (obj.Attributes.LayerIndex != matches[0].Index)
            {
                int oldIndex = obj.Attributes.LayerIndex;
                obj.Attributes.LayerIndex = matches[0].Index;
                doc.Objects.ModifyAttributes(obj, obj.Attributes, true);
                attributesModified = false;
            }
        }

        // Change translation if provided
        if (parameters["translation"] != null)
        {
            xform *= applyTranslation(parameters);
            geometryModified = true;
        }

        // Apply rotation if provided. Rotation is composed before scale on
        // purpose: scaling after a rotation applies a world-axis, non-uniform
        // scale to an already-rotated object, which shears it. Scaling first
        // (xform = T * R * S) keeps a combined scale and rotation a clean
        // similarity with no shear.
        if (parameters["rotation"] != null)
        {
            xform *= applyRotation(parameters, geometry);
            geometryModified = true;
        }

        // Apply scale if provided
        if (parameters["scale"] != null)
        {
            xform *= applyScale(parameters, geometry);
            geometryModified = true;
        }

        if (attributesModified)
        {
            // Update the object attributes if needed
            doc.Objects.ModifyAttributes(obj, obj.Attributes, true);
        }

        if (geometryModified)
        {
            // Update the object geometry if needed
            doc.Objects.Transform(obj, xform, true);
        }

        // Update views
        doc.Views.Redraw();

        var updated = Serializer.RhinoObject(getObjectByIdOrName(new JObject { ["id"] = obj.Id }));
        updated["visibility"] = VisibilityInfo(doc, obj);
        return updated;

    }

    private static bool IsLayerChainHidden(RhinoDoc doc, Rhino.DocObjects.Layer layer)
    {
        if (layer == null || !layer.IsVisible) return true;
        var parentId = layer.ParentLayerId;
        var guard = 0;
        while (parentId != Guid.Empty && guard++ < 32)
        {
            var parent = doc.Layers.FindId(parentId);
            if (parent == null) break;
            if (!parent.IsVisible) return true;
            if (parent.ParentLayerId == parent.Id) break;
            parentId = parent.ParentLayerId;
        }
        return false;
    }

}
