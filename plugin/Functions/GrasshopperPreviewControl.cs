using System;
using System.Collections.Generic;
using System.Linq;
using Grasshopper;
using Grasshopper.Kernel;
using Newtonsoft.Json.Linq;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private const int MaxReportedPreviewStates = 100;

    // The mode each definition had before gh_set_preview_enabled switched it off.
    private static readonly Dictionary<Guid, GH_PreviewMode> GhPreviewModeBeforeOff = new();

    // ReadOnly: the preview is a view setting, so it gets no Rhino undo record.
    [McpCommand("gh_set_preview_enabled", ReadOnly = true)]
    public JObject GhSetPreviewEnabled(JObject parameters)
    {
        bool enabled = parameters["enabled"]?.ToObject<bool?>() ?? throw McpException.InvalidArgumentError(
            "enabled is required.", "Pass true to draw the Grasshopper preview or false to switch it off.");
        var doc = GetActiveGrasshopperDocument();
        var before = doc.PreviewMode;
        if (!enabled && before != GH_PreviewMode.Disabled)
        {
            GhPreviewModeBeforeOff[doc.DocumentID] = before;
            doc.PreviewMode = GH_PreviewMode.Disabled;
        }
        else if (enabled && before == GH_PreviewMode.Disabled)
        {
            // Unknown when the user switched it off in Grasshopper.
            doc.PreviewMode = GhPreviewModeBeforeOff.Remove(doc.DocumentID, out var saved) ? saved : GH_PreviewMode.Shaded;
        }
        Instances.RedrawAll();

        return new JObject
        {
            ["enabled"] = enabled,
            ["previous_mode"] = before.ToString(),
            ["preview_mode"] = doc.PreviewMode.ToString(),
            ["visibility"] = GrasshopperVisibilityState(doc)
        };
    }

    /// <summary>One preview_policy, resolved and applied, and what it replaced.</summary>
    private sealed class GhPreviewPolicyRun
    {
        private readonly Dictionary<IGH_DocumentObject, bool> _hiddenBefore = new();

        public string Mode { get; init; }
        public HashSet<IGH_DocumentObject> Targets { get; init; }
        public List<IGH_DocumentObject> Scope { get; init; }
        public JObject AutoDisable { get; init; }
        public int AutoHiddenCount { get; set; }
        public IEnumerable<IGH_DocumentObject> Changed => _hiddenBefore.Keys;

        public void SetPreview(IGH_DocumentObject obj, bool visible)
        {
            if (obj is not IGH_PreviewObject preview) return;
            _hiddenBefore.TryAdd(obj, preview.Hidden);
            preview.Hidden = !visible;
        }

        public void Restore()
        {
            foreach (var (obj, hidden) in _hiddenBefore)
            {
                ((IGH_PreviewObject)obj).Hidden = hidden;
            }
        }
    }

    /// <summary>
    /// Shows and hides object previews. Selectors and scope are resolved before
    /// anything changes, so a refused policy leaves every preview as it was.
    /// </summary>
    private static GhPreviewPolicyRun ApplyPreviewPolicy(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        JObject policy,
        List<IGH_DocumentObject> touched,
        string graphId)
    {
        if (policy == null)
        {
            return null;
        }

        string mode = (OptionalString(policy, "mode") ?? "show").ToLowerInvariant();
        if (mode is not ("only" or "show" or "hide" or "all" or "none" or "exclude"))
        {
            throw McpException.InvalidArgumentError(
                $"Unknown preview_policy.mode '{mode}'.", "Use only, exclude, show, hide, all or none.");
        }
        var autoDisable = policy["auto_disable"] as JObject;
        bool scoped = mode is not ("show" or "hide");
        var run = new GhPreviewPolicyRun
        {
            Mode = mode,
            Targets = ResolveGraphTargets(doc, aliases, policy["targets"], "preview target").ToHashSet(),
            Scope = scoped || autoDisable != null
                ? ResolvePreviewScope(doc, aliases, policy, touched, graphId)
                : new List<IGH_DocumentObject>(),
            AutoDisable = autoDisable
        };

        if (scoped)
        {
            foreach (var obj in run.Scope)
            {
                run.SetPreview(obj, mode == "all" || (mode == "exclude" && !run.Targets.Contains(obj)));
            }
        }
        if (mode is "only" or "show" or "hide")
        {
            foreach (var obj in run.Targets)
            {
                run.SetPreview(obj, mode != "hide");
            }
        }
        return run;
    }

    private static List<IGH_DocumentObject> ResolvePreviewScope(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        JObject policy,
        List<IGH_DocumentObject> touched,
        string graphId)
    {
        var token = policy["scope"];
        if (token is JArray { Count: > 0 })
        {
            return ResolveGraphTargets(doc, aliases, token, "preview scope");
        }

        string policyGraphId = OptionalString(policy, "graph_id");
        string name = OptionalString(policy, "scope")?.ToLowerInvariant() ?? "graph";
        var scope = name switch
        {
            "document" => doc.Objects.ToList(),
            "touched" => touched,
            "graph" => GetGraphObjects(doc, policyGraphId ?? graphId),
            _ => throw McpException.InvalidArgumentError(
                $"Unknown preview_policy.scope '{name}'.", "Use graph, touched, document or a list of selectors.")
        };
        if (scope.Count == 0 && name == "graph" && policyGraphId == null)
        {
            scope = touched;
        }
        // Never widened to the whole definition: that would change previews nobody named.
        if (scope.Count == 0)
        {
            throw McpException.InvalidArgumentError(
                policyGraphId != null && name == "graph"
                    ? $"preview_policy found no objects with graph_id '{policyGraphId}'."
                    : "preview_policy has no objects in scope: this call touched none and named no existing graph.",
                "Pass graph_id, scope as a list of selectors, or scope \"document\" for the whole definition.");
        }
        return scope;
    }

    /// <summary>Hides noisy intermediate previews. Runs after the solve, when outputs hold their data.</summary>
    private static void HideNoisyPreviews(GH_Document doc, GhPreviewPolicyRun run)
    {
        if (run?.AutoDisable == null)
        {
            return;
        }
        var types = (run.AutoDisable["output_types"]?.ToObject<string[]>() ?? Array.Empty<string>())
            .ToHashSet(StringComparer.OrdinalIgnoreCase);
        int maxItems = run.AutoDisable["max_items"]?.ToObject<int?>() ?? int.MaxValue;
        foreach (var obj in run.Scope)
        {
            if (run.Targets.Contains(obj) || obj is not IGH_PreviewObject { Hidden: false } || obj.OnPingDocument() != doc)
            {
                continue;
            }
            var outputs = obj switch
            {
                IGH_Component component => component.Params.Output,
                IGH_Param param => new List<IGH_Param> { param },
                _ => new List<IGH_Param>()
            };
            if (outputs.Any(p => p.VolatileDataCount > maxItems || types.Contains(SafeParamTypeName(p))))
            {
                run.SetPreview(obj, false);
                run.AutoHiddenCount++;
            }
        }
    }

    private static JObject PreviewPolicyToJson(GH_Document doc, GhPreviewPolicyRun run)
    {
        if (run == null)
        {
            return null;
        }
        // An object this call also deleted has no final state.
        var states = run.Changed.Where(o => o.OnPingDocument() == doc).ToList();
        var result = new JObject
        {
            ["mode"] = run.Mode,
            ["final_state_count"] = states.Count,
            ["final_preview_state"] = new JArray(states.Take(MaxReportedPreviewStates).Select(obj =>
            {
                var state = new JObject
                {
                    ["instance_id"] = obj.InstanceGuid.ToString(),
                    ["nickname"] = obj.NickName,
                    ["preview"] = !((IGH_PreviewObject)obj).Hidden
                };
                AddGraphMetadataFields(state, obj);
                return state;
            }))
        };
        if (run.AutoDisable != null)
        {
            result["auto_hidden_count"] = run.AutoHiddenCount;
        }
        return result;
    }
}
