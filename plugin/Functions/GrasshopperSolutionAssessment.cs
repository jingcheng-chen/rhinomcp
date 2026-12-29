using System;
using System.Linq;
using Newtonsoft.Json.Linq;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Types;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    [McpCommand("gh_assess_solution", ReadOnly = true)]
    public JObject GhAssessSolution(JObject parameters)
    {
        var doc = GetActiveGrasshopperDocument();
        var components = doc.Objects.OfType<IGH_Component>().ToList();
        int previewVisible = doc.PreviewMode == GH_PreviewMode.Disabled ? 0 : doc.Objects.OfType<IGH_PreviewObject>().Count(p => !p.Hidden && p.IsPreviewCapable);
        int previewCapable = doc.Objects.OfType<IGH_PreviewObject>().Count(p => p.IsPreviewCapable);
        int totalDataItems = 0;
        int maxOutputItems = 0;
        int meshRayCount = 0;
        long estimatedRays = 0;
        var warnings = new JArray();
        foreach (var obj in components)
        {
            long rays = 0;
            foreach (var input in obj.Params.Input)
            {
                int count = input.VolatileDataCount;
                totalDataItems += count;
                if (count > maxOutputItems) maxOutputItems = count;
                if (input.Name == "P" || input.NickName == "P") rays = Math.Max(rays, count);
            }
            string typeName = obj.GetType().Name ?? "";
            string name = obj.Name ?? "";
            string nick = obj.NickName ?? "";
            bool looksLikeRay = typeName.IndexOf("MeshRay", StringComparison.OrdinalIgnoreCase) >= 0
                || name.IndexOf("Mesh Ray", StringComparison.OrdinalIgnoreCase) >= 0
                || nick.IndexOf("MeshRay", StringComparison.OrdinalIgnoreCase) >= 0
                || nick.IndexOf("Mesh Ray", StringComparison.OrdinalIgnoreCase) >= 0;
            if (looksLikeRay)
            {
                meshRayCount++;
                int meshFaces = 1;
                try
                {
                    var meshInput = obj.Params.Input.FirstOrDefault(i => i.Name == "M" || i.NickName == "M");
                    var meshData = meshInput?.VolatileData.AllData(true).OfType<GH_Mesh>().FirstOrDefault();
                    if (meshData?.Value != null) meshFaces = meshData.Value.Faces.Count;
                }
                catch { }
                estimatedRays += rays * meshFaces;
            }
        }
        string risk = "low";
        if (components.Count > 120 || previewVisible > 30 || estimatedRays > 500000) risk = "high";
        else if (components.Count > 40 || previewVisible > 10 || estimatedRays > 20000) risk = "medium";
        if (previewVisible > 10) warnings.Add($"Many preview objects are visible ({previewVisible}); preview rendering itself can slow a solve.");
        if (estimatedRays > 20000) warnings.Add($"Mesh Ray workload is estimated at ~{estimatedRays} ray/mesh-face operations.");
        if (doc.PreviewMode != GH_PreviewMode.Disabled && risk != "low")
            warnings.Add("Document preview is enabled during a potentially heavy solve; call gh_set_preview_enabled(false) first.");

        return new JObject
        {
            ["component_count"] = components.Count,
            ["preview_capable_count"] = previewCapable,
            ["preview_visible_count"] = previewVisible,
            ["preview_mode"] = doc.PreviewMode.ToString(),
            ["total_input_data_items"] = totalDataItems,
            ["max_output_items"] = maxOutputItems,
            ["mesh_ray_component_count"] = meshRayCount,
            ["estimated_mesh_ray_operations"] = estimatedRays,
            ["risk_level"] = risk,
            ["warnings"] = warnings,
            ["recommendations"] = new JArray
            {
                "Call gh_set_preview_enabled(false) before solving large graphs.",
                "Keep Mesh Ray input data small or split the workflow; no component-level cancellation is available yet.",
                "Save the definition with gh_save_document before expensive solves."
            }
        };
    }
}
