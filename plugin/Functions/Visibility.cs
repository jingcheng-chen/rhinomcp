using System;
using Newtonsoft.Json.Linq;
using Rhino;
using Rhino.DocObjects;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private static bool IsEffectivelyHidden(RhinoDoc doc, RhinoObject obj)
    {
        if (obj == null) return true;
        if (obj.IsHidden) return true;
        var layer = doc.Layers[obj.Attributes.LayerIndex];
        return IsLayerChainHidden(doc, layer);
    }

    private static JObject VisibilityInfo(RhinoDoc doc, RhinoObject obj)
    {
        var layer = doc.Layers[obj.Attributes.LayerIndex];
        bool layerHidden = IsLayerChainHidden(doc, layer);
        return new JObject
        {
            ["object_hidden"] = obj.IsHidden,
            ["layer_hidden"] = layerHidden,
            ["effective_visible"] = !obj.IsHidden && !layerHidden,
            ["locked"] = obj.IsLocked,
            ["layer"] = layer.FullPath ?? layer.Name
        };
    }
}
