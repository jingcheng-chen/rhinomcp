using System;
using System.Drawing;
using System.Linq;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;
using Rhino.Geometry;
using rhinomcp.Serializers;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("modify_objects")]
    public JObject ModifyObjects(JObject parameters)
    {
        bool all = parameters.ContainsKey("all");
        JArray objectParameters = (JArray)parameters["objects"];

        var doc = RhinoDoc.ActiveDoc;
        var objects = doc.Objects.ToList();

        if (all && objectParameters.Count == 1)
        {
            // Get the first modification parameters (excluding the "all" property)
            JObject firstModification = (JObject)objectParameters.FirstOrDefault()!;

            // Create new parameters object with all object IDs
            foreach (var obj in objects)
            {
                // Create a new copy of the modification parameters for each object
                JObject newModification = new JObject(firstModification) { ["id"] = obj.Id.ToString() };
                objectParameters.Add(newModification);
            }
        }

        int successCount = 0;
        int failureCount = 0;
        var errors = new JArray();

        // Each item's handler redraws every viewport. Hold redraw for the
        // batch so it costs one redraw however many items it has (#88).
        bool redrawWasEnabled = doc.Views.RedrawEnabled;
        doc.Views.RedrawEnabled = false;
        try
        {
            foreach (JObject parameter in objectParameters)
            {
                if (parameter.ContainsKey("id") || parameter.ContainsKey("name"))
                {
                    try
                    {
                        ModifyObject(parameter);
                        successCount++;
                    }
                    catch (Exception ex)
                    {
                        var identifier = parameter["id"]?.ToString() ?? parameter["name"]?.ToString() ?? "unknown";
                        errors.Add(new JObject
                        {
                            ["id"] = identifier,
                            ["error"] = ex.Message
                        });
                        failureCount++;
                    }
                }
            }
        }
        finally
        {
            doc.Views.RedrawEnabled = redrawWasEnabled;
        }

        doc.Views.Redraw();

        return new JObject
        {
            ["success_count"] = successCount,
            ["failure_count"] = failureCount,
            ["total"] = successCount + failureCount,
            ["errors"] = errors
        };
    }
}