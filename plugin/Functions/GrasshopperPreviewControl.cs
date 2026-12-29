using System;
using System.Collections.Generic;
using System.Linq;
using Grasshopper.Kernel;
using Newtonsoft.Json.Linq;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private static readonly Dictionary<Guid, GH_PreviewMode> GhPreviousPreviewModes = new();

    [McpCommand("gh_set_preview_enabled")]
    public JObject GhSetPreviewEnabled(JObject parameters)
    {
        if (parameters["enabled"] == null)
        {
            throw McpException.InvalidArgumentError(
                "enabled is required.",
                "Pass enabled=true to restore Grasshopper document preview or enabled=false to suppress all preview rendering.");
        }

        bool enabled = parameters["enabled"]!.ToObject<bool>();
        var doc = GetActiveGrasshopperDocument();
        GH_PreviewMode previousMode = doc.PreviewMode;
        if (!enabled)
        {
            GhPreviousPreviewModes[doc.DocumentID] = previousMode;
            doc.PreviewMode = GH_PreviewMode.Disabled;
        }
        else
        {
            GH_PreviewMode restore = GH_PreviewMode.Shaded;
            if (GhPreviousPreviewModes.TryGetValue(doc.DocumentID, out var saved))
            {
                restore = saved == GH_PreviewMode.Disabled ? GH_PreviewMode.Shaded : saved;
            }
            doc.PreviewMode = restore;
            GhPreviousPreviewModes.Remove(doc.DocumentID);
        }

        RedrawGrasshopperCanvas();
        return new JObject
        {
            ["success"] = true,
            ["enabled"] = enabled,
            ["previous_mode"] = previousMode.ToString(),
            ["preview_mode"] = doc.PreviewMode.ToString(),
            ["effective_preview_count"] = CountEffectiveGrasshopperPreviews(doc),
            ["visibility"] = GrasshopperVisibilityState(doc)
        };
    }

    private static int CountEffectiveGrasshopperPreviews(GH_Document doc)
    {
        if (doc == null || doc.PreviewMode == GH_PreviewMode.Disabled)
        {
            return 0;
        }
        return doc.Objects.OfType<IGH_PreviewObject>().Count(p => !p.Hidden && p.IsPreviewCapable);
    }
}
