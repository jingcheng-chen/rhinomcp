using System;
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
    /// - visible: Optional boolean; false hides the object, true shows it. The layer stays as it is
    /// </param>
    /// <returns>JSON object with updated object info</returns>
    /// <exception cref="InvalidOperationException">Thrown when object is not found</exception>
    [McpCommand("modify_object")]
    public JObject ModifyObject(JObject parameters)
    {
        var doc = RhinoDoc.ActiveDoc;
        var obj = getObjectByIdOrName(parameters);

        // Visibility is a state in the object table, not an attribute edit. A
        // hidden object is shown before the other edits and hidden after them,
        // so they always work on a visible object. Locked objects are visible.
        bool? visible = parameters["visible"]?.ToObject<bool?>();
        if (visible == false && obj.IsLocked)
            throw new McpException(
                McpException.InvalidArgument,
                $"Object '{obj.Id}' is locked, and Rhino cannot hide a locked object",
                "Call update_object_attributes with locked=false and visible=false instead.");
        if (visible == true && obj.IsHidden)
        {
            doc.Objects.Show(obj.Id, true);
            obj = doc.Objects.FindId(obj.Id);
        }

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

        if (visible == false)
        {
            doc.Objects.Hide(obj.Id, true);
        }

        // Update views
        doc.Views.Redraw();

        return Serializer.RhinoObject(getObjectByIdOrName(new JObject { ["id"] = obj.Id }));

    }
}