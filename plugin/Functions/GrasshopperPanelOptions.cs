using System;
using System.Drawing;
using System.Linq;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Special;
using Newtonsoft.Json.Linq;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    // Display options only a Panel has. On any other object they are refused,
    // never ignored: an agent that set them must not read success as "applied".
    private static readonly string[] PanelOptionKeys = { "size", "draw_paths", "draw_indices" };

    /// <summary>
    /// Apply size / draw_paths / draw_indices from a create or update spec.
    /// A key that is absent or null leaves that property as it is. Everything
    /// is validated before anything changes, so a bad value changes nothing.
    /// </summary>
    private static void ApplyPanelOptions(IGH_DocumentObject obj, JObject spec)
    {
        var given = PanelOptionKeys
            .Where(key => spec[key] != null && spec[key]!.Type != JTokenType.Null)
            .ToList();
        if (given.Count == 0)
        {
            return;
        }

        if (obj is not GH_Panel panel)
        {
            // A new object has no nickname yet, so fall back to its type name.
            string label = string.IsNullOrEmpty(obj.NickName) ? obj.Name : obj.NickName;
            throw new ArgumentException(
                $"{string.Join(", ", given)} applies to a Panel only; '{label}' is not a Panel (it is: {obj.Name}).");
        }

        SizeF? size = given.Contains("size") ? ReadPanelSize(spec["size"]!) : null;
        bool? drawPaths = given.Contains("draw_paths") ? ReadPanelFlag(spec, "draw_paths") : null;
        bool? drawIndices = given.Contains("draw_indices") ? ReadPanelFlag(spec, "draw_indices") : null;

        if (drawPaths.HasValue)
        {
            panel.Properties.DrawPaths = drawPaths.Value;
        }
        if (drawIndices.HasValue)
        {
            panel.Properties.DrawIndices = drawIndices.Value;
        }
        if (size.HasValue)
        {
            if (panel.Attributes == null)
            {
                panel.CreateAttributes();
            }
            // A Panel's pivot is its top-left corner and its layout keeps the
            // size of Bounds, so resizing from the pivot leaves it in place.
            var pivot = panel.Attributes.Pivot;
            panel.Attributes.Bounds = new RectangleF(pivot.X, pivot.Y, size.Value.Width, size.Value.Height);
            panel.Attributes.ExpireLayout();
        }
    }

    private static SizeF ReadPanelSize(JToken token)
    {
        const string shape = "size must be [width, height] with two positive numbers.";
        if (token is not JArray array || array.Count != 2)
        {
            throw new ArgumentException(shape);
        }

        var values = new float[2];
        for (int i = 0; i < 2; i++)
        {
            if (array[i].Type != JTokenType.Integer && array[i].Type != JTokenType.Float)
            {
                throw new ArgumentException(shape);
            }
            double value = array[i].ToObject<double>();
            if (double.IsNaN(value) || double.IsInfinity(value) || value <= 0)
            {
                throw new ArgumentException(shape);
            }
            values[i] = (float)value;
        }
        return new SizeF(values[0], values[1]);
    }

    private static bool ReadPanelFlag(JObject spec, string key)
    {
        if (spec[key]!.Type != JTokenType.Boolean)
        {
            throw new ArgumentException($"{key} must be true or false.");
        }
        return spec[key]!.ToObject<bool>();
    }

    /// <summary>
    /// The size Grasshopper gives the Panel, which can differ from the size
    /// asked for: Grasshopper enforces its own minimum.
    /// </summary>
    private static SizeF PanelSize(GH_Panel panel)
    {
        if (panel.Attributes == null)
        {
            panel.CreateAttributes();
        }
        panel.Attributes.ExpireLayout();
        panel.Attributes.PerformLayout();
        return panel.Attributes.Bounds.Size;
    }

    private static void AddPanelDisplayState(JObject result, GH_Panel panel)
    {
        var size = PanelSize(panel);
        result["size"] = new JArray { size.Width, size.Height };
        result["draw_paths"] = panel.Properties.DrawPaths;
        result["draw_indices"] = panel.Properties.DrawIndices;
    }
}
