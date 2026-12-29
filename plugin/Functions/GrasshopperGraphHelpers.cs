using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Reflection;
using Grasshopper.Kernel;
using Grasshopper.Kernel.Special;
using Grasshopper.Kernel.Types;
using Newtonsoft.Json.Linq;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    private const string GhMetaAlias = "rhinomcp.alias";
    private const string GhMetaGraphId = "rhinomcp.graph_id";
    private const string GhMetaRole = "rhinomcp.role";
    private static readonly MethodInfo GhSetStringValueMethod = typeof(GH_DocumentObject).GetMethod(
        "SetValue",
        BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic,
        null,
        new[] { typeof(string), typeof(string) },
        null);
    private static readonly MethodInfo GhGetStringValueMethod = typeof(GH_DocumentObject).GetMethod(
        "GetValue",
        BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic,
        null,
        new[] { typeof(string), typeof(string) },
        null);

    private sealed class GhObjectSnapshot
    {
        public IGH_DocumentObject Object { get; init; }
        public string NickName { get; init; }
        public bool HasAttributes { get; init; }
        public PointF Pivot { get; init; }
        public bool? Preview { get; init; }
        public bool? Enabled { get; init; }
        public string Alias { get; init; }
        public string GraphId { get; init; }
        public string Role { get; init; }
        public JObject Special { get; init; }
    }

    private static string CreateGraphId(string requestedGraphId)
    {
        return string.IsNullOrWhiteSpace(requestedGraphId)
            ? $"MCPGraph_{DateTime.UtcNow:yyyyMMddHHmmssfff}"
            : requestedGraphId.Trim();
    }

    private static void ApplyGraphMetadata(IGH_DocumentObject obj, string alias, string graphId, string role = null)
    {
        if (obj is not GH_DocumentObject docObject)
        {
            return;
        }
        if (!string.IsNullOrWhiteSpace(alias))
        {
            SetGraphMetadataValue(docObject, GhMetaAlias, alias.Trim());
        }
        if (!string.IsNullOrWhiteSpace(graphId))
        {
            SetGraphMetadataValue(docObject, GhMetaGraphId, graphId.Trim());
        }
        if (!string.IsNullOrWhiteSpace(role))
        {
            SetGraphMetadataValue(docObject, GhMetaRole, role.Trim());
        }
    }

    private static string GraphMetadataValue(IGH_DocumentObject obj, string key)
    {
        return obj is GH_DocumentObject docObject ? GetGraphMetadataValue(docObject, key) : "";
    }

    private static void SetGraphMetadataValue(GH_DocumentObject docObject, string key, string value)
    {
        GhSetStringValueMethod?.Invoke(docObject, new object[] { key, value ?? "" });
    }

    private static string GetGraphMetadataValue(GH_DocumentObject docObject, string key)
    {
        return GhGetStringValueMethod?.Invoke(docObject, new object[] { key, "" })?.ToString() ?? "";
    }

    private static JObject GraphMetadataToJson(IGH_DocumentObject obj)
    {
        var metadata = new JObject();
        string alias = GraphMetadataValue(obj, GhMetaAlias);
        string graphId = GraphMetadataValue(obj, GhMetaGraphId);
        string role = GraphMetadataValue(obj, GhMetaRole);
        if (!string.IsNullOrEmpty(alias)) metadata["alias"] = alias;
        if (!string.IsNullOrEmpty(graphId)) metadata["graph_id"] = graphId;
        if (!string.IsNullOrEmpty(role)) metadata["role"] = role;
        return metadata;
    }

    private static void AddGraphMetadataFields(JObject result, IGH_DocumentObject obj)
    {
        string alias = GraphMetadataValue(obj, GhMetaAlias);
        string graphId = GraphMetadataValue(obj, GhMetaGraphId);
        string role = GraphMetadataValue(obj, GhMetaRole);
        if (!string.IsNullOrEmpty(alias)) result["alias"] = alias;
        if (!string.IsNullOrEmpty(graphId)) result["graph_id"] = graphId;
        if (!string.IsNullOrEmpty(role)) result["role"] = role;

        var metadata = GraphMetadataToJson(obj);
        if (metadata.Count > 0)
        {
            result["metadata"] = metadata;
        }
    }

    private static GhObjectSnapshot CaptureObjectSnapshot(IGH_DocumentObject obj)
    {
        return new GhObjectSnapshot
        {
            Object = obj,
            NickName = obj.NickName,
            HasAttributes = obj.Attributes != null,
            Pivot = obj.Attributes?.Pivot ?? PointF.Empty,
            Preview = obj is IGH_PreviewObject previewObj ? !previewObj.Hidden : null,
            Enabled = obj is IGH_ActiveObject activeObj ? !activeObj.Locked : null,
            Alias = GraphMetadataValue(obj, GhMetaAlias),
            GraphId = GraphMetadataValue(obj, GhMetaGraphId),
            Role = GraphMetadataValue(obj, GhMetaRole),
            Special = CaptureSpecialComponentValue(obj)
        };
    }

    private static void RestoreObjectSnapshot(GhObjectSnapshot snapshot)
    {
        var obj = snapshot.Object;
        obj.NickName = snapshot.NickName;
        if (snapshot.HasAttributes)
        {
            if (obj.Attributes == null)
            {
                obj.CreateAttributes();
            }
            obj.Attributes.Pivot = snapshot.Pivot;
            obj.Attributes.ExpireLayout();
        }
        if (snapshot.Preview.HasValue && obj is IGH_PreviewObject previewObj)
        {
            previewObj.Hidden = !snapshot.Preview.Value;
        }
        if (snapshot.Enabled.HasValue && obj is IGH_ActiveObject activeObj)
        {
            activeObj.Locked = !snapshot.Enabled.Value;
        }
        if (obj is GH_DocumentObject docObject)
        {
            SetGraphMetadataValue(docObject, GhMetaAlias, snapshot.Alias ?? "");
            SetGraphMetadataValue(docObject, GhMetaGraphId, snapshot.GraphId ?? "");
            SetGraphMetadataValue(docObject, GhMetaRole, snapshot.Role ?? "");
        }
        RestoreSpecialComponentValue(obj, snapshot.Special);
        obj.ExpireSolution(true);
    }

    private static JObject CaptureSpecialComponentValue(IGH_DocumentObject obj)
    {
        if (obj is GH_NumberSlider slider)
        {
            return new JObject
            {
                ["type"] = "number_slider",
                ["value"] = (double)slider.CurrentValue,
                ["min"] = (double)slider.Slider.Minimum,
                ["max"] = (double)slider.Slider.Maximum,
                ["decimals"] = slider.Slider.DecimalPlaces
            };
        }
        if (obj is GH_BooleanToggle toggle)
        {
            return new JObject
            {
                ["type"] = "boolean_toggle",
                ["value"] = toggle.Value
            };
        }
        if (obj is GH_Panel panel)
        {
            var panelSize = PanelSize(panel);
            return new JObject
            {
                ["type"] = "panel",
                ["content"] = panel.UserText,
                ["size"] = new JArray { panelSize.Width, panelSize.Height },
                ["draw_paths"] = panel.Properties.DrawPaths,
                ["draw_indices"] = panel.Properties.DrawIndices
            };
        }
        if (obj is GH_ValueList valueList)
        {
            int selectedIndex = -1;
            for (int i = 0; i < valueList.ListItems.Count; i++)
            {
                if (valueList.ListItems[i].Selected)
                {
                    selectedIndex = i;
                    break;
                }
            }
            return new JObject
            {
                ["type"] = "value_list",
                ["selected_index"] = selectedIndex
            };
        }
        return null;
    }

    private static void RestoreSpecialComponentValue(IGH_DocumentObject obj, JObject snapshot)
    {
        if (snapshot == null)
        {
            return;
        }

        string type = OptionalString(snapshot, "type");
        if (type == "number_slider" && obj is GH_NumberSlider slider)
        {
            slider.Slider.Minimum = snapshot["min"]?.ToObject<decimal>() ?? slider.Slider.Minimum;
            slider.Slider.Maximum = snapshot["max"]?.ToObject<decimal>() ?? slider.Slider.Maximum;
            slider.Slider.DecimalPlaces = Clamp(snapshot["decimals"]?.ToObject<int>() ?? slider.Slider.DecimalPlaces, 0, 12);
            SetNumberSliderValue(slider, snapshot["value"]?.ToObject<decimal>() ?? slider.CurrentValue);
        }
        else if (type == "boolean_toggle" && obj is GH_BooleanToggle toggle)
        {
            toggle.Value = snapshot["value"]?.ToObject<bool>() ?? toggle.Value;
            toggle.ExpireSolution(true);
        }
        else if (type == "panel" && obj is GH_Panel panel)
        {
            panel.SetUserText(snapshot["content"]?.ToString() ?? "");
            ApplyPanelOptions(panel, snapshot);
            panel.ExpireSolution(true);
        }
        else if (type == "value_list" && obj is GH_ValueList valueList)
        {
            int selectedIndex = snapshot["selected_index"]?.ToObject<int>() ?? -1;
            if (selectedIndex >= 0 && selectedIndex < valueList.ListItems.Count)
            {
                valueList.SelectItem(selectedIndex);
            }
            valueList.ExpireSolution(true);
        }
    }

    private static IGH_DocumentObject ResolveGraphObject(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        string selector,
        string role)
    {
        if (string.IsNullOrWhiteSpace(selector))
        {
            throw new ArgumentException($"Missing Grasshopper {role} selector.");
        }

        if (aliases != null && aliases.TryGetValue(selector, out var aliased))
        {
            return aliased;
        }

        if (Guid.TryParse(selector, out var guid))
        {
            var byId = doc.FindObject(guid, true);
            if (byId != null)
            {
                return byId;
            }
        }

        var aliasMatches = doc.Objects
            .Where(o => GraphMetadataValue(o, GhMetaAlias).Equals(selector, StringComparison.OrdinalIgnoreCase))
            .ToList();
        if (aliasMatches.Count > 1)
        {
            throw new InvalidOperationException($"Grasshopper {role} selector alias '{selector}' is ambiguous; use a GUID.");
        }
        if (aliasMatches.Count == 1)
        {
            return aliasMatches[0];
        }

        var nicknameMatches = doc.Objects
            .Where(o => o.NickName.Equals(selector, StringComparison.OrdinalIgnoreCase))
            .ToList();
        if (nicknameMatches.Count > 1)
        {
            throw new InvalidOperationException($"Grasshopper {role} selector nickname '{selector}' is ambiguous; use an alias or GUID.");
        }
        if (nicknameMatches.Count == 1)
        {
            return nicknameMatches[0];
        }

        throw new InvalidOperationException($"Grasshopper {role} selector '{selector}' was not found.");
    }

    private static List<IGH_DocumentObject> ResolveGraphTargets(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        JToken targetsToken,
        string role)
    {
        var targets = targetsToken as JArray;
        if (targets == null || targets.Count == 0)
        {
            return new List<IGH_DocumentObject>();
        }
        return targets.Select(token => ResolveGraphObject(doc, aliases, token.ToString(), role)).Distinct().ToList();
    }

    private static List<IGH_DocumentObject> GetGraphObjects(GH_Document doc, string graphId)
    {
        if (string.IsNullOrWhiteSpace(graphId))
        {
            return new List<IGH_DocumentObject>();
        }
        return doc.Objects
            .Where(o => GraphMetadataValue(o, GhMetaGraphId).Equals(graphId, StringComparison.OrdinalIgnoreCase))
            .ToList();
    }

    private static readonly string[] GroupSpecKeys = { "name", "label", "nickname", "alias", "role", "targets", "color" };

    private static JArray CreateGrasshopperGroups(
        GH_Document doc,
        JArray groupSpecs,
        Dictionary<string, IGH_DocumentObject> aliases,
        IEnumerable<IGH_DocumentObject> defaultObjects,
        string graphId,
        List<IGH_DocumentObject> createdObjects = null)
    {
        var createdGroups = new JArray();
        if (groupSpecs == null)
        {
            return createdGroups;
        }

        foreach (var specToken in groupSpecs)
        {
            if (specToken is not JObject spec)
            {
                throw new ArgumentException("Each group entry must be an object.");
            }

            var unknownKeys = spec.Properties().Select(p => p.Name).Where(k => !GroupSpecKeys.Contains(k)).ToList();
            if (unknownKeys.Count > 0)
            {
                throw new ArgumentException(
                    $"Unknown group key(s): {string.Join(", ", unknownKeys)}. A group takes {string.Join(", ", GroupSpecKeys)}; list its members in targets.");
            }

            string name = OptionalString(spec, "name") ?? OptionalString(spec, "label") ?? OptionalString(spec, "nickname");
            if (string.IsNullOrWhiteSpace(name))
            {
                throw new ArgumentException("Group name is required.");
            }

            var targets = ResolveGraphTargets(doc, aliases, spec["targets"], $"group '{name}' target");
            if (targets.Count == 0)
            {
                targets = defaultObjects?.Where(o => o is not GH_Group).Distinct().ToList() ?? new List<IGH_DocumentObject>();
            }
            if (targets.Count == 0)
            {
                continue;
            }

            var group = new GH_Group { NickName = name };
            var colorArray = spec["color"]?.ToObject<int[]>();
            if (colorArray != null)
            {
                if (colorArray.Length != 3 && colorArray.Length != 4)
                {
                    throw new ArgumentException($"Group '{name}' color must be [r, g, b] or [r, g, b, a], each 0-255.");
                }
                group.Colour = Color.FromArgb(
                    colorArray.Length == 4 ? Clamp(colorArray[3], 0, 255) : 255,
                    Clamp(colorArray[0], 0, 255),
                    Clamp(colorArray[1], 0, 255),
                    Clamp(colorArray[2], 0, 255));
            }
            foreach (var target in targets)
            {
                group.AddObject(target.InstanceGuid);
            }

            ApplyGraphMetadata(group, OptionalString(spec, "alias"), graphId, OptionalString(spec, "role") ?? "group");
            doc.AddObject(group, false);
            createdObjects?.Add(group);
            if (!string.IsNullOrWhiteSpace(OptionalString(spec, "alias")))
            {
                aliases[OptionalString(spec, "alias")] = group;
            }
            var groupResult = new JObject
            {
                ["instance_id"] = group.InstanceGuid.ToString(),
                ["name"] = group.NickName,
                ["object_count"] = targets.Count,
                ["color"] = new JArray { group.Colour.R, group.Colour.G, group.Colour.B, group.Colour.A }
            };
            AddGraphMetadataFields(groupResult, group);
            createdGroups.Add(groupResult);
        }
        return createdGroups;
    }

    private static JObject ApplyPreviewPolicy(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        JObject policy,
        IEnumerable<IGH_DocumentObject> touchedObjects,
        string graphId)
    {
        if (policy == null)
        {
            return null;
        }

        string mode = (OptionalString(policy, "mode") ?? "only_targets").ToLowerInvariant();
        var targets = ResolveGraphTargets(doc, aliases, policy["targets"], "preview target");
        var finalStates = new Dictionary<Guid, JObject>();
        var targetIds = new HashSet<Guid>(targets.Select(t => t.InstanceGuid));
        var touched = touchedObjects?.Where(o => o != null).Distinct().ToList() ?? new List<IGH_DocumentObject>();

        void SetPreview(IGH_DocumentObject obj, bool visible)
        {
            if (obj is not IGH_PreviewObject previewObj)
            {
                return;
            }
            previewObj.Hidden = !visible;
            var state = new JObject
            {
                ["instance_id"] = obj.InstanceGuid.ToString(),
                ["nickname"] = obj.NickName,
                ["preview"] = visible
            };
            AddGraphMetadataFields(state, obj);
            finalStates[obj.InstanceGuid] = state;
        }

        List<IGH_DocumentObject> ResolveScope()
        {
            var scopeToken = policy["scope"];
            if (scopeToken is JArray)
            {
                return ResolveGraphTargets(doc, aliases, scopeToken, "preview scope");
            }
            if (scopeToken != null && scopeToken.Type == JTokenType.String)
            {
                string scopeName = scopeToken.ToString().Trim().ToLowerInvariant();
                if (scopeName == "touched")
                {
                    return touched.ToList();
                }
                if (scopeName == "document")
                {
                    return doc.Objects.Where(o => o is not GH_Group).ToList();
                }
                if (scopeName == "graph")
                {
                    var graphObjects = GetGraphObjects(doc, OptionalString(policy, "graph_id") ?? graphId);
                    return graphObjects.Count > 0 ? graphObjects : touched.ToList();
                }
                return ResolveGraphTargets(doc, aliases, scopeToken, "preview scope");
            }

            string scopeGraphId = OptionalString(policy, "graph_id") ?? graphId;
            var result = GetGraphObjects(doc, scopeGraphId);
            if (result.Count == 0)
            {
                result = touched.ToList();
            }
            if (result.Count == 0)
            {
                result = doc.Objects.Where(o => o is not GH_Group).ToList();
            }
            return result;
        }

        switch (mode)
        {
            case "all":
            {
                foreach (var obj in ResolveScope())
                {
                    SetPreview(obj, true);
                }
                break;
            }
            case "none":
            {
                foreach (var obj in ResolveScope())
                {
                    SetPreview(obj, false);
                }
                break;
            }
            case "only":
            case "only_targets":
            {
                foreach (var obj in ResolveScope())
                {
                    SetPreview(obj, false);
                }
                foreach (var obj in targets)
                {
                    SetPreview(obj, true);
                }
                break;
            }
            case "exclude":
            {
                foreach (var obj in ResolveScope())
                {
                    SetPreview(obj, !targetIds.Contains(obj.InstanceGuid));
                }
                break;
            }
            case "show":
            {
                foreach (var obj in targets)
                {
                    SetPreview(obj, true);
                }
                break;
            }
            case "hide":
            {
                foreach (var obj in targets)
                {
                    SetPreview(obj, false);
                }
                break;
            }
            default:
                throw McpException.InvalidArgumentError(
                    $"Unsupported preview_policy.mode '{mode}'. Supported modes: all, none, only_targets, exclude, only, show, hide.",
                    "Use mode='only_targets' with targets to show only the final output, mode='exclude' to hide noisy intermediates, or the legacy only/show/hide forms.");
        }

        JToken autoDisable = policy["auto_disable"];
        if (autoDisable is JObject autoDisableSpec)
        {
            var noisyTypes = new HashSet<string>(
                (autoDisableSpec["output_types"] as JArray ?? new JArray())
                    .Select(t => t.ToString())
                    .Where(t => !string.IsNullOrWhiteSpace(t)),
                StringComparer.OrdinalIgnoreCase);
            int? maxItems = autoDisableSpec["max_items"]?.ToObject<int?>();
            var scope = ResolveScope();
            foreach (var obj in scope)
            {
                if (obj is not IGH_Component component || targetIds.Contains(obj.InstanceGuid))
                {
                    continue;
                }
                bool noisyType = noisyTypes.Count > 0 && component.Params.Output.Any(
                    p => noisyTypes.Contains(p.TypeName) || noisyTypes.Contains(p.Name));
                bool tooMany = maxItems.HasValue && component.Params.Output.Any(p => p.VolatileDataCount > maxItems.Value);
                if (noisyType || tooMany)
                {
                    SetPreview(obj, false);
                }
            }
        }

        return new JObject
        {
            ["mode"] = mode,
            ["final_state_count"] = finalStates.Count,
            ["final_preview_state"] = new JArray(finalStates.Values),
            ["effective_preview_count"] = CountEffectiveGrasshopperPreviews(doc),
            ["doc_preview_mode"] = doc.PreviewMode.ToString()
        };
    }
    private static JObject VerifyGrasshopperOutputs(
        GH_Document doc,
        Dictionary<string, IGH_DocumentObject> aliases,
        JObject verifySpec)
    {
        if (verifySpec == null)
        {
            return null;
        }

        long solutionDurationMs = 0;
        if (OptionalBool(verifySpec, "run_solution", false))
        {
            var solutionStopwatch = Stopwatch.StartNew();
            RunGrasshopperSolution(doc, true);
            solutionStopwatch.Stop();
            solutionDurationMs = solutionStopwatch.ElapsedMilliseconds;
        }

        var checks = new JArray();
        bool allPassed = true;
        foreach (var outputToken in verifySpec["outputs"] as JArray ?? new JArray())
        {
            if (outputToken is not JObject outputSpec)
            {
                throw new ArgumentException("Each verification output must be an object.");
            }

            var obj = ResolveGraphObject(doc, aliases, OptionalString(outputSpec, "target") ?? OptionalString(outputSpec, "alias"), "verification target");
            var outputParam = FindOutputParam(
                obj,
                GetParamIndex(outputSpec, isOutput: true),
                GetParamName(outputSpec, isOutput: true));
            if (outputParam == null)
            {
                throw new InvalidOperationException($"Could not find verification output parameter on '{obj.NickName}'.");
            }
            if (!ParamHasData(outputParam))
            {
                EnsureInputSourcesHaveData(obj);
                ComputeGrasshopperObject(obj);
            }
            if (!ParamHasData(outputParam))
            {
                obj.ExpireSolution(true);
                RunGrasshopperSolution(doc, false);
            }

            var itemInfos = GrasshopperDataItems(outputParam).ToList();
            int dataCount = outputParam.VolatileData.DataCount;
            bool passed = true;
            var failures = new JArray();

            int? expectCountMin = outputSpec["expect_count_min"]?.ToObject<int?>();
            if (expectCountMin.HasValue && dataCount < expectCountMin.Value)
            {
                passed = false;
                failures.Add($"Expected at least {expectCountMin.Value} item(s), got {dataCount}.");
            }

            int? expectCountExact = outputSpec["expect_count_exact"]?.ToObject<int?>();
            if (expectCountExact.HasValue && dataCount != expectCountExact.Value)
            {
                passed = false;
                failures.Add($"Expected exactly {expectCountExact.Value} item(s), got {dataCount}.");
            }

            string expectType = OptionalString(outputSpec, "expect_type");
            if (!string.IsNullOrEmpty(expectType) && !itemInfos.Any(item => item.Type.Equals(expectType, StringComparison.OrdinalIgnoreCase)))
            {
                passed = false;
                failures.Add($"Expected output type '{expectType}'.");
            }

            string expectAllType = OptionalString(outputSpec, "expect_all_type");
            if (!string.IsNullOrEmpty(expectAllType) &&
                (itemInfos.Count == 0 || !itemInfos.All(item => item.Type.Equals(expectAllType, StringComparison.OrdinalIgnoreCase))))
            {
                passed = false;
                failures.Add($"Expected all output items to be type '{expectAllType}'.");
            }

            bool? expectSolid = outputSpec["expect_solid"]?.ToObject<bool?>();
            if (expectSolid.HasValue && !itemInfos.Any(item => item.IsSolid == expectSolid.Value))
            {
                passed = false;
                failures.Add($"Expected solid={expectSolid.Value}.");
            }

            bool? expectAllSolid = outputSpec["expect_all_solid"]?.ToObject<bool?>();
            if (expectAllSolid.HasValue &&
                (itemInfos.Count == 0 || !itemInfos.All(item => item.IsSolid == expectAllSolid.Value)))
            {
                passed = false;
                failures.Add($"Expected all output items to have solid={expectAllSolid.Value}.");
            }

            bool expectNoRuntimeWarnings =
                OptionalBool(verifySpec, "expect_no_runtime_warnings", false) ||
                OptionalBool(outputSpec, "expect_no_runtime_warnings", false);
            var runtimeMessages = obj is IGH_ActiveObject activeObject
                ? RuntimeMessagesToJson(activeObject)
                : new JArray();
            if (expectNoRuntimeWarnings && runtimeMessages.Any(message =>
                    message?["level"]?.ToString() == GH_RuntimeMessageLevel.Warning.ToString() ||
                    message?["level"]?.ToString() == GH_RuntimeMessageLevel.Error.ToString()))
            {
                passed = false;
                failures.Add("Expected no runtime warnings or errors.");
            }

            if (!passed)
            {
                allPassed = false;
            }

            int maxItems = Clamp(OptionalInt(outputSpec, "max_items", 5), 0, 100);
            checks.Add(new JObject
            {
                ["target"] = obj.NickName,
                ["alias"] = GraphMetadataValue(obj, GhMetaAlias),
                ["instance_id"] = obj.InstanceGuid.ToString(),
                ["param_name"] = outputParam.Name,
                ["passed"] = passed,
                ["data_count"] = dataCount,
                ["branch_count"] = outputParam.VolatileData.PathCount,
                ["sample"] = new JArray(itemInfos.Take(maxItems).Select(item => item.Json)),
                ["runtime_messages"] = runtimeMessages,
                ["failures"] = failures
            });
        }

        return new JObject
        {
            ["passed"] = allPassed,
            ["check_count"] = checks.Count,
            ["solution_duration_ms"] = solutionDurationMs,
            ["checks"] = checks
        };
    }

    private sealed class GrasshopperDataItemInfo
    {
        public string Type { get; init; }
        public bool? IsSolid { get; init; }
        public JToken Json { get; init; }
    }

    private static IEnumerable<GrasshopperDataItemInfo> GrasshopperDataItems(IGH_Param param)
    {
        foreach (var path in param.VolatileData.Paths)
        {
            foreach (var item in param.VolatileData.get_Branch(path))
            {
                yield return new GrasshopperDataItemInfo
                {
                    Type = GrasshopperItemType(item),
                    IsSolid = item is GH_Brep brep ? brep.Value?.IsSolid : null,
                    Json = ExtractGrasshopperValue(item)
                };
            }
        }
    }

    private static string GrasshopperItemType(object item)
    {
        if (item is GH_Number) return "Number";
        if (item is GH_Integer) return "Integer";
        if (item is GH_Boolean) return "Boolean";
        if (item is GH_String) return "String";
        if (item is GH_Point) return "Point";
        if (item is GH_Vector) return "Vector";
        if (item is GH_Plane) return "Plane";
        if (item is GH_Line) return "Line";
        if (item is GH_Circle) return "Circle";
        if (item is GH_Curve) return "Curve";
        if (item is GH_Surface) return "Surface";
        if (item is GH_Brep) return "Brep";
        if (item is GH_Mesh) return "Mesh";
        return item is IGH_Goo goo ? goo.TypeName : item?.GetType().Name ?? "Null";
    }

    /// <summary>
    /// A parameter's TypeName without tripping Grasshopper. GH_Param&lt;T&gt;.TypeName
    /// instantiates T, and for an abstract or interface T (IGH_Goo, as on the
    /// placeholder Grasshopper puts in for a missing plugin's component)
    /// Grasshopper opens a modal "Grasshopper breakpoint" dialog before it
    /// throws, which blocks Rhino's UI thread and with it every MCP command
    /// (issue #93). Such a parameter reports its data type's name instead.
    /// </summary>
    internal static string SafeParamTypeName(IGH_Param param)
    {
        if (param == null) return "Unknown";
        try
        {
            Type dataType = param.Type;
            bool cannotInstantiate = dataType != null && (dataType.IsInterface || dataType.IsAbstract);
            if (cannotInstantiate && !OverridesTypeName(param))
                return dataType.Name;
            return param.TypeName;
        }
        catch (Exception)
        {
            return param.Type?.Name ?? "Unknown";
        }
    }

    // True when a class below GH_Param<T> supplies its own TypeName, which then
    // does not instantiate T (Param_GenericObject reports "Generic Data").
    private static bool OverridesTypeName(IGH_Param param)
    {
        var declaring = param.GetType().GetProperty("TypeName", BindingFlags.Public | BindingFlags.Instance)?.DeclaringType;
        return declaring != null
            && !(declaring.IsGenericType && declaring.GetGenericTypeDefinition() == typeof(GH_Param<>));
    }

    private static JObject BuildGrasshopperDiagnostics(IEnumerable<IGH_DocumentObject> objects)
    {
        var objectList = objects?
            .Where(o => o != null && o is not GH_Group)
            .Distinct()
            .ToList() ?? new List<IGH_DocumentObject>();

        var diagnostics = new JArray();
        int warningCount = 0;
        int errorCount = 0;
        int outputCount = 0;
        int outputsWithData = 0;
        int totalOutputDataCount = 0;

        foreach (var obj in objectList)
        {
            var messages = obj is IGH_ActiveObject activeObject
                ? RuntimeMessagesToJson(activeObject)
                : new JArray();
            warningCount += messages.Count(m => m?["level"]?.ToString() == GH_RuntimeMessageLevel.Warning.ToString());
            errorCount += messages.Count(m => m?["level"]?.ToString() == GH_RuntimeMessageLevel.Error.ToString());

            var outputs = new JArray();
            if (obj is IGH_Component component)
            {
                for (int i = 0; i < component.Params.Output.Count; i++)
                {
                    outputs.Add(ParamDiagnosticToJson(component.Params.Output[i], i));
                }
            }
            else if (obj is IGH_Param param)
            {
                outputs.Add(ParamDiagnosticToJson(param, 0));
            }

            foreach (var output in outputs.OfType<JObject>())
            {
                outputCount++;
                int dataCount = output["data_count"]?.ToObject<int>() ?? 0;
                totalOutputDataCount += dataCount;
                if (dataCount > 0)
                {
                    outputsWithData++;
                }
            }
            int itemOutputsWithData = outputs
                .OfType<JObject>()
                .Count(o => (o["data_count"]?.ToObject<int>() ?? 0) > 0);

            var item = new JObject
            {
                ["instance_id"] = obj.InstanceGuid.ToString(),
                ["alias"] = GraphMetadataValue(obj, GhMetaAlias),
                ["graph_id"] = GraphMetadataValue(obj, GhMetaGraphId),
                ["role"] = GraphMetadataValue(obj, GhMetaRole),
                ["name"] = obj.Name,
                ["nickname"] = obj.NickName,
                ["category"] = obj.Category,
                ["subcategory"] = obj.SubCategory,
                ["runtime_message_level"] = obj is IGH_ActiveObject diagnosticActive
                    ? diagnosticActive.RuntimeMessageLevel.ToString()
                    : null,
                ["runtime_messages"] = messages,
                ["output_count"] = outputs.Count,
                ["outputs_with_data"] = itemOutputsWithData,
                ["outputs"] = outputs
            };
            AddSpecialGrasshopperState(item, obj);
            diagnostics.Add(item);
        }

        return new JObject
        {
            ["object_count"] = objectList.Count,
            ["output_count"] = outputCount,
            ["outputs_with_data"] = outputsWithData,
            ["total_output_data_count"] = totalOutputDataCount,
            ["warning_count"] = warningCount,
            ["error_count"] = errorCount,
            ["objects"] = diagnostics
        };
    }

    private static JObject ParamDiagnosticToJson(IGH_Param param, int index)
    {
        return new JObject
        {
            ["index"] = index,
            ["name"] = param.Name,
            ["nickname"] = param.NickName,
            ["type"] = SafeParamTypeName(param),
            ["access"] = param.Access.ToString(),
            ["has_data"] = ParamHasData(param),
            ["data_count"] = param.VolatileData.DataCount,
            ["branch_count"] = param.VolatileData.PathCount
        };
    }

    private static JObject BuildGraphSummary(
        GH_Document doc,
        IEnumerable<IGH_DocumentObject> preferredObjects,
        string graphId,
        JObject verification)
    {
        var objects = preferredObjects?.Distinct().ToList() ?? new List<IGH_DocumentObject>();
        if (objects.Count == 0)
        {
            objects = GetGraphObjects(doc, graphId);
        }

        var controls = new JArray();
        var outputs = new JArray();
        foreach (var obj in objects)
        {
            string role = GraphMetadataValue(obj, GhMetaRole);
            bool isControl = obj is GH_NumberSlider || obj is GH_BooleanToggle || obj is GH_ValueList;
            bool isOutput = role.Equals("output", StringComparison.OrdinalIgnoreCase) || obj is GH_Panel;
            if (isControl)
            {
                var control = new JObject
                {
                    ["alias"] = GraphMetadataValue(obj, GhMetaAlias),
                    ["name"] = obj.Name,
                    ["nickname"] = obj.NickName,
                    ["instance_id"] = obj.InstanceGuid.ToString()
                };
                AddSpecialGrasshopperState(control, obj);
                controls.Add(control);
            }
            if (isOutput)
            {
                outputs.Add(new JObject
                {
                    ["alias"] = GraphMetadataValue(obj, GhMetaAlias),
                    ["name"] = obj.Name,
                    ["nickname"] = obj.NickName,
                    ["instance_id"] = obj.InstanceGuid.ToString(),
                    ["role"] = role
                });
            }
        }

        return new JObject
        {
            ["graph_id"] = graphId,
            ["object_count"] = objects.Count,
            ["controls"] = controls,
            ["adjustable_parameters"] = controls.DeepClone(),
            ["outputs"] = outputs,
            ["verification"] = verification
        };
    }
}
