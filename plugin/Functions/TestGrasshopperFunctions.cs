using System;
using System.Collections.Generic;
using System.Linq;
using System.Threading;
using Newtonsoft.Json.Linq;
using Rhino;

namespace RhinoMCPPlugin.Functions;

public partial class RhinoMCPFunctions
{
    /// <summary>
    /// Tests Grasshopper handler functions against the active Grasshopper canvas.
    /// This is intentionally separate from TestAllFunctions because it requires
    /// Grasshopper to be open with an active document.
    /// </summary>
    /// <param name="visualMode">If true, leaves test objects on the Grasshopper canvas for inspection</param>
    /// <param name="delayMs">Delay in milliseconds between tests in visual mode (0 = no delay)</param>
    /// <returns>JObject with test results for each Grasshopper handler group</returns>
    public JObject TestGrasshopperFunctions(bool visualMode = false, int delayMs = 500)
    {
        var results = new JObject();
        var createdIds = new List<string>();
        string sliderAId = null;
        string sliderBId = null;
        string addId = null;
        string panelId = null;
        int initialObjectCount = 0;

        void VisualUpdate(string testName)
        {
            if (!visualMode) return;

            RhinoApp.WriteLine($"  >> {testName}");
            RedrawGrasshopperCanvas(new System.Drawing.PointF(260, 90));
            if (delayMs <= 0)
            {
                RhinoApp.Wait();
                return;
            }

            var stopwatch = System.Diagnostics.Stopwatch.StartNew();
            while (stopwatch.ElapsedMilliseconds < delayMs)
            {
                RhinoApp.Wait();
                Thread.Sleep(10);
            }
        }

        void AddCreatedId(JObject result)
        {
            var id = result["instance_id"]?.ToString();
            if (!string.IsNullOrEmpty(id))
            {
                createdIds.Add(id);
            }
        }

        void Record(string name, Action test)
        {
            try
            {
                test();
                RecordPass(name);
            }
            catch (Exception e)
            {
                results[name] = new JObject { ["status"] = "fail", ["error"] = e.Message };
            }
        }

        void RecordPass(string name, string note = null)
        {
            var result = new JObject { ["status"] = "pass" };
            if (!string.IsNullOrEmpty(note))
            {
                result["note"] = note;
            }
            results[name] = result;
            VisualUpdate(name);
        }

        try
        {
            Record("gh_create_document", () =>
            {
                var created = GhCreateDocument(new JObject
                {
                    ["new_if_missing"] = true,
                    ["make_active"] = true,
                    ["open_canvas"] = true
                });
                if (created["has_document"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException(created["message"]?.ToString() ?? "Failed to create or activate Grasshopper document.");
                }
                initialObjectCount = created["object_count"]?.ToObject<int>() ?? 0;
            });

            if (results["gh_create_document"]?["status"]?.ToString() != "pass")
            {
                return results;
            }

            Record("gh_get_document_info", () =>
            {
                var info = GhGetDocumentInfo(new JObject());
                if (info["has_document"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException(
                        "No active Grasshopper document. Open Grasshopper and create/open a document before running mcptest Grasshopper=On.");
                }
            });

            if (results["gh_get_document_info"]?["status"]?.ToString() != "pass")
            {
                return results;
            }

            Record("gh_search_components", () =>
            {
                var search = GhSearchComponents(new JObject
                {
                    ["query"] = "Addition",
                    ["limit"] = 5
                });
                if ((search["count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("Could not find the Grasshopper Addition component.");
                }
            });

            Record("gh_list_component_categories", () =>
            {
                var categories = GhListComponentCategories(new JObject());
                if ((categories["category_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("No Grasshopper component categories were returned.");
                }
            });

            Record("gh_get_available_components", () =>
            {
                var available = GhGetAvailableComponents(new JObject { ["limit"] = 10 });
                if ((available["count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("No available Grasshopper components were returned.");
                }
            });

            Record("gh_get_component_type_info", () =>
            {
                var typeInfo = GhGetComponentTypeInfo(new JObject { ["name"] = "Addition" });
                if (typeInfo["success"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException(typeInfo["message"]?.ToString() ?? "Addition type lookup failed.");
                }
                if ((typeInfo["input_count"]?.ToObject<int>() ?? 0) < 2)
                {
                    throw new InvalidOperationException("Addition component did not expose the expected inputs.");
                }
            });

            Record("gh_batch_get_component_type_info", () =>
            {
                var batchInfo = GhBatchGetComponentTypeInfo(new JObject
                {
                    ["components"] = new JArray
                    {
                        new JObject { ["name"] = "Number Slider" },
                        new JObject { ["name"] = "Addition" },
                        new JObject { ["name"] = "Panel" }
                    }
                });
                if ((batchInfo["found_count"]?.ToObject<int>() ?? 0) != 3)
                {
                    throw new InvalidOperationException("Batch type info did not resolve the expected components.");
                }
            });

            Record("gh_batch_search_components", () =>
            {
                var batch = GhBatchSearchComponents(new JObject
                {
                    ["queries"] = new JArray { "Number Slider", "Addition", "Panel" }
                });
                if ((batch["found_count"]?.ToObject<int>() ?? 0) < 3)
                {
                    throw new InvalidOperationException("Batch search did not resolve the expected Grasshopper components.");
                }
            });

            Record("gh_build_graph", () =>
            {
                var graph = GhBuildGraph(new JObject
                {
                    ["components"] = new JArray
                    {
                        new JObject
                        {
                            ["alias"] = "bg_a",
                            ["component_name"] = "Number Slider",
                            ["nickname"] = "BG_A",
                            ["value"] = 1.25,
                            ["min"] = 0,
                            ["max"] = 10,
                            ["decimals"] = 2
                        },
                        new JObject
                        {
                            ["alias"] = "bg_b",
                            ["component_name"] = "Number Slider",
                            ["nickname"] = "BG_B",
                            ["value"] = 2.75,
                            ["min"] = 0,
                            ["max"] = 10,
                            ["decimals"] = 2
                        },
                        new JObject
                        {
                            ["alias"] = "bg_add",
                            ["component_name"] = "Addition",
                            ["nickname"] = "BG_Add"
                        },
                        new JObject
                        {
                            ["alias"] = "bg_panel",
                            ["component_name"] = "Panel",
                            ["nickname"] = "BG_Out"
                        }
                    },
                    ["connections"] = new JArray
                    {
                        new JObject { ["source"] = "bg_a", ["target"] = "bg_add", ["target_input_index"] = 0 },
                        new JObject { ["source"] = "bg_b", ["target"] = "bg_add", ["target_input_index"] = 1 },
                        new JObject { ["source"] = "bg_add", ["source_output_index"] = 0, ["target"] = "bg_panel" }
                    },
                    ["layout"] = new JObject
                    {
                        ["enabled"] = true,
                        ["start_position"] = new JArray { 40, 260 },
                        ["x_spacing"] = 220,
                        ["y_spacing"] = 90,
                        ["max_columns"] = 2
                    },
                    ["recompute"] = true,
                    ["rollback_on_error"] = true
                });

                if ((graph["component_count"]?.ToObject<int>() ?? 0) != 4)
                {
                    throw new InvalidOperationException("gh_build_graph did not create the expected components.");
                }
                if ((graph["connection_count"]?.ToObject<int>() ?? 0) != 3)
                {
                    throw new InvalidOperationException("gh_build_graph did not create the expected connections.");
                }
                if ((graph["layout"]?["layout_count"]?.ToObject<int>() ?? 0) != 4)
                {
                    throw new InvalidOperationException("gh_build_graph did not lay out the expected components.");
                }
                if ((graph["layout"]?["max_columns"]?.ToObject<int>() ?? 0) != 2)
                {
                    throw new InvalidOperationException("gh_build_graph did not apply wrapped layout max_columns.");
                }
                if ((graph["diagnostics"]?["object_count"]?.ToObject<int>() ?? 0) != 4)
                {
                    throw new InvalidOperationException("gh_build_graph did not return diagnostics for created components.");
                }

                var aliases = graph["aliases"] as JObject;
                foreach (string alias in new[] { "bg_a", "bg_b", "bg_add", "bg_panel" })
                {
                    var id = aliases?[alias]?.ToString();
                    if (string.IsNullOrEmpty(id))
                    {
                        throw new InvalidOperationException($"gh_build_graph did not return alias '{alias}'.");
                    }
                    createdIds.Add(id);
                }
            });

            Record("gh_mutate_graph", () =>
            {
                var mutation = GhMutateGraph(new JObject
                {
                    ["graph_id"] = "MCPTestMutation",
                    ["operations"] = new JArray
                    {
                        new JObject
                        {
                            ["op"] = "create",
                            ["alias"] = "mut_panel",
                            ["component_name"] = "Panel",
                            ["nickname"] = "Mut_Out",
                            ["role"] = "output"
                        },
                        new JObject
                        {
                            ["op"] = "set",
                            ["target"] = "bg_a",
                            ["value"] = 2.0,
                            ["min"] = 0,
                            ["max"] = 10,
                            ["decimals"] = 2
                        },
                        new JObject
                        {
                            ["op"] = "connect",
                            ["source"] = "bg_add",
                            ["source_output_index"] = 0,
                            ["target"] = "mut_panel"
                        },
                        new JObject
                        {
                            ["op"] = "update",
                            ["target"] = "bg_b",
                            ["preview"] = false
                        },
                        new JObject { ["op"] = "recompute" }
                    },
                    ["preview_policy"] = new JObject
                    {
                        ["mode"] = "only",
                        ["targets"] = new JArray { "mut_panel" },
                        ["scope"] = new JArray { "bg_a", "bg_b", "bg_add", "mut_panel" }
                    },
                    ["groups"] = new JArray
                    {
                        new JObject
                        {
                            ["name"] = "Mutation Output",
                            ["targets"] = new JArray { "bg_a", "bg_b", "bg_add", "mut_panel" },
                            ["color"] = new JArray { 180, 220, 255 }
                        }
                    },
                    ["layout"] = new JObject
                    {
                        ["enabled"] = true,
                        ["targets"] = new JArray { "bg_a", "bg_b", "bg_add", "mut_panel" },
                        ["start_position"] = new JArray { 40, 430 },
                        ["max_columns"] = 2
                    },
                    ["verify"] = new JObject
                    {
                        ["run_solution"] = true,
                        ["outputs"] = new JArray
                        {
                            new JObject
                            {
                                ["target"] = "bg_add",
                                ["output_index"] = 0,
                                ["expect_count_min"] = 1,
                                ["expect_type"] = "Number"
                            }
                        }
                    },
                    ["recompute"] = true,
                    ["rollback_on_error"] = true
                });

                if (mutation["success"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException("gh_mutate_graph did not report success.");
                }
                if (mutation["verification"]?["passed"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException($"gh_mutate_graph verification failed: {mutation["verification"]}");
                }
                if (mutation["verified"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException("gh_mutate_graph did not expose top-level verified=true.");
                }
                if ((mutation["layout"]?["max_columns"]?.ToObject<int>() ?? 0) != 2)
                {
                    throw new InvalidOperationException("gh_mutate_graph did not apply wrapped layout max_columns.");
                }
                if ((mutation["diagnostics"]?["object_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("gh_mutate_graph did not return diagnostics.");
                }

                var operations = mutation["operations"] as JArray;
                foreach (var op in operations?.OfType<JObject>() ?? Enumerable.Empty<JObject>())
                {
                    if (op["op"]?.ToString() == "create")
                    {
                        var id = op["instance_id"]?.ToString();
                        if (!string.IsNullOrEmpty(id))
                        {
                            createdIds.Add(id);
                        }
                    }
                }
                foreach (var group in (mutation["groups"] as JArray)?.OfType<JObject>() ?? Enumerable.Empty<JObject>())
                {
                    var id = group["instance_id"]?.ToString();
                    if (!string.IsNullOrEmpty(id))
                    {
                        createdIds.Add(id);
                    }
                }
            });

            Record("gh_build_graph values and groups", () =>
            {
                var graph = GhBuildGraph(new JObject
                {
                    ["graph_id"] = "MCPTestValuesGroups",
                    ["components"] = new JArray
                    {
                        new JObject { ["alias"] = "vg_note", ["component_name"] = "Scribble", ["text"] = "Parameters" },
                        new JObject { ["alias"] = "vg_int", ["component_name"] = "Integer", ["value"] = 1200 },
                        new JObject { ["alias"] = "vg_panel", ["component_name"] = "Panel" }
                    },
                    ["connections"] = new JArray { new JObject { ["source"] = "vg_int", ["target"] = "vg_panel" } },
                    ["groups"] = new JArray
                    {
                        new JObject
                        {
                            ["name"] = "Values",
                            ["targets"] = new JArray { "vg_int", "vg_panel" },
                            ["color"] = new JArray { 26, 74, 232, 150 }
                        }
                    }
                });
                foreach (var id in (graph["aliases"] as JObject)?.Properties().Select(p => p.Value.ToString()) ?? Enumerable.Empty<string>())
                {
                    createdIds.Add(id);
                }
                var group = (graph["groups"] as JArray)?.OfType<JObject>().FirstOrDefault()
                    ?? throw new InvalidOperationException("gh_build_graph created no group.");
                createdIds.Add(group["instance_id"]?.ToString());

                var integer = (graph["diagnostics"]?["objects"] as JArray)?.OfType<JObject>()
                    .FirstOrDefault(o => o["alias"]?.ToString() == "vg_int");
                if ((integer?["outputs_with_data"]?.ToObject<int>() ?? 0) != 1)
                {
                    throw new InvalidOperationException("An Integer parameter created with a value holds no data.");
                }
                if ((group["object_count"]?.ToObject<int>() ?? 0) != 2)
                {
                    throw new InvalidOperationException($"A group with two targets holds {group["object_count"]} objects.");
                }
                if (group["color"]?.ToString(Newtonsoft.Json.Formatting.None) != "[26,74,232,150]")
                {
                    throw new InvalidOperationException($"Group color [26,74,232,150] came back as {group["color"]?.ToString(Newtonsoft.Json.Formatting.None)}.");
                }

                bool refused = false;
                try
                {
                    GhBuildGraph(new JObject
                    {
                        ["graph_id"] = "MCPTestValuesGroups",
                        ["components"] = new JArray { new JObject { ["alias"] = "vg_extra", ["component_name"] = "Panel" } },
                        ["groups"] = new JArray { new JObject { ["name"] = "Typo", ["members"] = new JArray { "vg_extra" } } }
                    });
                }
                catch (ArgumentException)
                {
                    refused = true;
                }
                if (!refused)
                {
                    throw new InvalidOperationException("A group with an unknown key was accepted.");
                }
            });

            Record("gh_capture_preview", () =>
            {
                var previewGraph = GhBuildGraph(new JObject
                {
                    ["graph_id"] = "MCPTestPreview",
                    ["components"] = new JArray
                    {
                        new JObject
                        {
                            ["alias"] = "preview_point",
                            ["component_name"] = "Point",
                            ["nickname"] = "PreviewPt",
                            ["role"] = "output"
                        }
                    },
                    ["values"] = new JArray
                    {
                        new JObject
                        {
                            ["target"] = "preview_point",
                            ["value"] = new JArray { 0, 0, 0 }
                        }
                    },
                    ["recompute"] = true,
                    ["rollback_on_error"] = true
                });

                var previewAliases = previewGraph["aliases"] as JObject;
                var previewPointId = previewAliases?["preview_point"]?.ToString();
                if (!string.IsNullOrEmpty(previewPointId))
                {
                    createdIds.Add(previewPointId);
                }

                var preview = GhCapturePreview(new JObject
                {
                    ["graph_id"] = "MCPTestPreview",
                    ["viewport"] = "top",
                    ["width"] = 160,
                    ["height"] = 120,
                    ["show_grid"] = false,
                    ["show_axes"] = false,
                    ["recompute"] = true
                });
                if (string.IsNullOrWhiteSpace(preview["image_data"]?.ToString()))
                {
                    throw new InvalidOperationException("gh_capture_preview did not return image data.");
                }
                if ((preview["captured_preview_object_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("gh_capture_preview did not capture any preview-capable objects.");
                }
            });

            Record("gh_bake", () =>
            {
                var rhinoDoc = RhinoDoc.ActiveDoc;
                var graph = GhBuildGraph(new JObject
                {
                    ["graph_id"] = "MCPTestBake",
                    ["components"] = new JArray
                    {
                        new JObject { ["alias"] = "bake_box", ["component_name"] = "Center Box" },
                        new JObject { ["alias"] = "bake_parts", ["component_name"] = "Deconstruct Brep" },
                        new JObject { ["alias"] = "bake_group", ["component_name"] = "Group" },
                        new JObject { ["alias"] = "bake_numbers", ["component_name"] = "Series" }
                    },
                    ["connections"] = new JArray
                    {
                        new JObject { ["source"] = "bake_box", ["target"] = "bake_parts" },
                        new JObject { ["source"] = "bake_box", ["target"] = "bake_group" }
                    }
                });
                foreach (var alias in ((JObject)graph["aliases"]).Properties()) createdIds.Add(alias.Value.ToString());

                int before = CountActiveObjects(rhinoDoc);
                string layer = rhinoDoc.Layers.CurrentLayer.FullPath;
                var baked = new List<Guid>();
                try
                {
                    // Outputs of each kind: 12 curves, 8 points, one brep, one group of one.
                    foreach (var (component, output, count) in new[]
                    {
                        ("bake_parts", "Edges", 12), ("bake_parts", "Vertices", 8),
                        ("bake_box", "Box", 1), ("bake_group", "Group", 1)
                    })
                    {
                        var result = GhBake(new JObject
                        {
                            ["nickname"] = component, ["output_name"] = output, ["layer"] = layer
                        });
                        baked.AddRange(result["created_ids"].Select(id => Guid.Parse(id.ToString())));
                        if (result["baked_count"].ToObject<int>() != count)
                            throw new InvalidOperationException($"{output}: baked {result["baked_count"]} objects, expected {count}.");
                    }
                    if (CountActiveObjects(rhinoDoc) != before + 22)
                        throw new InvalidOperationException("gh_bake reported other objects than it added.");

                    bool refused = false;
                    try { GhBake(new JObject { ["nickname"] = "bake_numbers", ["layer"] = layer }); }
                    catch (McpException) { refused = true; }
                    if (!refused || CountActiveObjects(rhinoDoc) != before + 22)
                        throw new InvalidOperationException("gh_bake did not refuse an output that holds numbers.");
                }
                finally
                {
                    foreach (var id in baked) rhinoDoc.Objects.Delete(id, true);
                }
            });

            Record("gh_save_document", () =>
            {
                var definition = GetActiveGrasshopperDocument();
                string pathBefore = definition.FilePath;
                bool modifiedBefore = definition.IsModified;
                string path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), $"rhinomcp-test-{Guid.NewGuid():N}.gh");
                try
                {
                    var saved = GhSaveDocument(new JObject { ["path"] = path });
                    if (!System.IO.File.Exists(path) || saved["object_count"]?.ToObject<int>() != definition.ObjectCount)
                        throw new InvalidOperationException("gh_save_document did not save the whole definition.");
                    if (definition.FilePath != pathBefore || definition.IsModified != modifiedBefore)
                        throw new InvalidOperationException("gh_save_document changed the open definition.");

                    bool refused = false;
                    try { GhSaveDocument(new JObject { ["path"] = path }); }
                    catch (McpException) { refused = true; }
                    if (!refused)
                        throw new InvalidOperationException("gh_save_document replaced a file without overwrite.");
                }
                finally
                {
                    System.IO.File.Delete(path);
                }
            });

            Record("gh_rhino_object_as_input", () =>
            {
                var rhinoDoc = RhinoDoc.ActiveDoc;
                // A disk is a trimmed plane: losing the trim would measure 100, not 78.54.
                var disk = Rhino.Geometry.Brep.CreateTrimmedPlane(
                    Rhino.Geometry.Plane.WorldXY,
                    new Rhino.Geometry.Circle(Rhino.Geometry.Plane.WorldXY, 5).ToNurbsCurve());
                var diskId = rhinoDoc.Objects.AddBrep(disk);
                var pointId = rhinoDoc.Objects.AddPoint(new Rhino.Geometry.Point3d(1, 2, 3));
                try
                {
                    JObject FromRhino(Guid id) => new() { ["kind"] = "rhino_id", ["id"] = id.ToString() };
                    var graph = GhBuildGraph(new JObject
                    {
                        ["graph_id"] = "MCPTestRhinoInput",
                        ["components"] = new JArray
                        {
                            new JObject { ["alias"] = "ri_surface", ["component_name"] = "Surface", ["value"] = FromRhino(diskId) },
                            new JObject { ["alias"] = "ri_area", ["component_name"] = "Area" },
                            new JObject { ["alias"] = "ri_curve", ["component_name"] = "Curve" }
                        },
                        ["connections"] = new JArray { new JObject { ["source"] = "ri_surface", ["target"] = "ri_area" } }
                    });
                    foreach (var alias in ((JObject)graph["aliases"]).Properties()) createdIds.Add(alias.Value.ToString());

                    double Area() => GhGetParameterValue(new JObject { ["nickname"] = "ri_area", ["output_name"] = "Area" })
                        .SelectToken("values[0].items[0]")?.ToObject<double>() ?? 0;
                    double wired = Area();
                    if (Math.Abs(wired - 78.54) > 0.01)
                        throw new InvalidOperationException($"The trimmed face measured {wired}, expected 78.54.");

                    foreach (var (target, input, value) in new (string, string, JToken)[]
                    {
                        ("ri_area", "Geometry", 5),
                        ("ri_area", "Geometry", FromRhino(Guid.NewGuid())),
                        ("ri_curve", null, FromRhino(pointId))
                    })
                    {
                        bool refused = false;
                        var request = new JObject { ["nickname"] = target, ["value"] = value };
                        if (input != null) request["input_name"] = input;
                        try { GhSetParameterValue(request); }
                        catch (McpException) { refused = true; }
                        if (!refused) throw new InvalidOperationException($"{target} accepted {value.ToString(Newtonsoft.Json.Formatting.None)}.");
                    }
                    if (Math.Abs(Area() - wired) > 1e-9)
                        throw new InvalidOperationException("A refused value disconnected the input.");
                }
                finally
                {
                    rhinoDoc.Objects.Delete(diskId, true);
                    rhinoDoc.Objects.Delete(pointId, true);
                }
            });

            Record("gh_preview_policy_and_switch", () =>
            {
                var graph = GhBuildGraph(new JObject
                {
                    ["graph_id"] = "MCPTestPreview",
                    ["components"] = new JArray
                    {
                        new JObject { ["alias"] = "pv_series", ["component_name"] = "Series" },
                        new JObject { ["alias"] = "pv_points", ["component_name"] = "Construct Point" },
                        new JObject { ["alias"] = "pv_box", ["component_name"] = "Center Box" }
                    },
                    ["connections"] = new JArray { new JObject { ["source"] = "pv_series", ["target"] = "pv_points" } },
                    // Ten points against one box; only the solve tells them apart.
                    ["preview_policy"] = new JObject { ["mode"] = "all", ["auto_disable"] = new JObject { ["max_items"] = 5 } }
                });
                foreach (var alias in ((JObject)graph["aliases"]).Properties()) createdIds.Add(alias.Value.ToString());

                var definition = GetActiveGrasshopperDocument();
                bool Shown(string alias) => !((Grasshopper.Kernel.IGH_PreviewObject)ResolveGraphObject(definition, null, alias, "test")).Hidden;
                void Expect(string step, bool points, bool box)
                {
                    if (Shown("pv_points") != points || Shown("pv_box") != box)
                        throw new InvalidOperationException($"{step}: points shown {Shown("pv_points")}, box shown {Shown("pv_box")}.");
                }
                JObject Mutate(JObject policy, string graphId = "MCPTestPreview", JObject verify = null) => GhMutateGraph(new JObject
                {
                    ["graph_id"] = graphId,
                    ["operations"] = new JArray { new JObject { ["op"] = "recompute" } },
                    ["preview_policy"] = policy,
                    ["verify"] = verify,
                    ["fail_on_verification_error"] = true
                });
                void ExpectRefused(string step, Action call)
                {
                    try { call(); }
                    catch (Exception e) when (e is McpException or InvalidOperationException) { return; }
                    throw new InvalidOperationException($"{step} was accepted.");
                }

                Expect("auto_disable", false, true);
                Mutate(new JObject { ["mode"] = "exclude", ["targets"] = new JArray { "pv_box" } });
                Expect("exclude", true, false);
                ExpectRefused("An empty scope", () => Mutate(new JObject { ["mode"] = "none" }, "MCPTestNoSuchGraph"));
                Expect("empty scope", true, false);
                ExpectRefused("A failed verification", () => Mutate(
                    new JObject { ["mode"] = "all" },
                    verify: new JObject { ["outputs"] = new JArray { new JObject { ["target"] = "pv_box", ["expect_count_exact"] = 9 } } }));
                Expect("rollback", true, false);

                var modeBefore = definition.PreviewMode;
                try
                {
                    definition.PreviewMode = Grasshopper.Kernel.GH_PreviewMode.Wireframe;
                    GhSetPreviewEnabled(new JObject { ["enabled"] = false });
                    GhSetPreviewEnabled(new JObject { ["enabled"] = false });
                    if (definition.PreviewMode != Grasshopper.Kernel.GH_PreviewMode.Disabled)
                        throw new InvalidOperationException("gh_set_preview_enabled did not switch the preview off.");
                    GhSetPreviewEnabled(new JObject { ["enabled"] = true });
                    if (definition.PreviewMode != Grasshopper.Kernel.GH_PreviewMode.Wireframe)
                        throw new InvalidOperationException($"The preview came back as {definition.PreviewMode}, not Wireframe.");
                }
                finally
                {
                    definition.PreviewMode = modeBefore;
                }
            });

            Record("gh_mutate_graph_fail_on_verification_error", () =>
            {
                bool threw = false;
                try
                {
                    GhMutateGraph(new JObject
                    {
                        ["graph_id"] = "MCPTestMutation",
                        ["operations"] = new JArray { new JObject { ["op"] = "recompute" } },
                        ["verify"] = new JObject
                        {
                            ["run_solution"] = true,
                            ["outputs"] = new JArray
                            {
                                new JObject
                                {
                                    ["target"] = "bg_add",
                                    ["output_index"] = 0,
                                    ["expect_count_exact"] = 999
                                }
                            }
                        },
                        ["fail_on_verification_error"] = true,
                        ["recompute"] = true,
                        ["rollback_on_error"] = true
                    });
                }
                catch (Exception e)
                {
                    threw = true;
                    if (!e.Message.Contains("Grasshopper verification failed", StringComparison.OrdinalIgnoreCase))
                    {
                        throw new InvalidOperationException($"Unexpected verification failure message: {e.Message}");
                    }
                }

                if (!threw)
                {
                    throw new InvalidOperationException("gh_mutate_graph did not fail when verification failed with fail_on_verification_error=true.");
                }
            });

            Record("gh_get_graph", () =>
            {
                var graph = GhGetGraph(new JObject
                {
                    ["graph_id"] = "MCPTestMutation",
                    ["include_values"] = true,
                    ["max_items"] = 5
                });
                if ((graph["object_count"]?.ToObject<int>() ?? 0) < 2)
                {
                    throw new InvalidOperationException("gh_get_graph did not return the expected mutation graph objects.");
                }
            });

            Record("gh_clear_graph", () =>
            {
                var cleared = GhClearGraph(new JObject
                {
                    ["graph_id"] = "MCPTestMutation",
                    ["include_groups"] = true,
                    ["recompute"] = false
                });
                if ((cleared["deleted_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("gh_clear_graph did not delete the expected mutation graph objects.");
                }

                var remaining = GhGetGraph(new JObject { ["graph_id"] = "MCPTestMutation" });
                if ((remaining["object_count"]?.ToObject<int>() ?? 0) != 0)
                {
                    throw new InvalidOperationException("gh_clear_graph left tagged mutation graph objects behind.");
                }

                var idsToRemove = createdIds
                    .Where(id =>
                    {
                        try
                        {
                            return GetActiveGrasshopperDocument().FindObject(Guid.Parse(id), true) == null;
                        }
                        catch
                        {
                            return false;
                        }
                    })
                    .ToList();
                foreach (var id in idsToRemove)
                {
                    createdIds.Remove(id);
                }
            });

            Record("gh_add_component", () =>
            {
                var sliderA = GhAddComponent(new JObject
                {
                    ["component_name"] = "Number Slider",
                    ["nickname"] = "A",
                    ["position"] = new JArray { 40, 40 },
                    ["value"] = 3.5,
                    ["min"] = 0,
                    ["max"] = 10,
                    ["decimals"] = 2
                });
                AddCreatedId(sliderA);
                sliderAId = sliderA["instance_id"]?.ToString();

                var sliderB = GhAddComponent(new JObject
                {
                    ["component_name"] = "Number Slider",
                    ["nickname"] = "B",
                    ["position"] = new JArray { 40, 140 },
                    ["value"] = 4.5,
                    ["min"] = 0,
                    ["max"] = 10,
                    ["decimals"] = 2
                });
                AddCreatedId(sliderB);
                sliderBId = sliderB["instance_id"]?.ToString();

                var addition = GhAddComponent(new JObject
                {
                    ["component_name"] = "Addition",
                    ["nickname"] = "Add",
                    ["position"] = new JArray { 240, 80 }
                });
                AddCreatedId(addition);
                addId = addition["instance_id"]?.ToString();

                var panel = GhAddComponent(new JObject
                {
                    ["component_name"] = "Panel",
                    ["nickname"] = "Out",
                    ["position"] = new JArray { 420, 40 },
                    ["content"] = "MCP Grasshopper test"
                });
                AddCreatedId(panel);
                panelId = panel["instance_id"]?.ToString();

                if (string.IsNullOrEmpty(sliderAId) ||
                    string.IsNullOrEmpty(sliderBId) ||
                    string.IsNullOrEmpty(addId) ||
                    string.IsNullOrEmpty(panelId))
                {
                    throw new InvalidOperationException("One or more Grasshopper test components did not return an instance_id.");
                }
            });

            Record("gh_list_components", () =>
            {
                var components = GhListComponents(new JObject
                {
                    ["name"] = "Add",
                    ["limit"] = 10
                });
                if ((components["count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("Added Grasshopper Addition component was not listed.");
                }
            });

            Record("gh_get_component_info", () =>
            {
                var info = GhGetComponentInfo(new JObject { ["instance_id"] = addId });
                if (info["instance_id"]?.ToString() != addId)
                {
                    throw new InvalidOperationException("Component info did not return the expected Addition instance.");
                }
            });

            Record("gh_set_parameter_value", () =>
            {
                var sliderASet = GhSetParameterValue(new JObject
                {
                    ["instance_id"] = sliderAId,
                    ["value"] = 3.5,
                    ["min"] = 0,
                    ["max"] = 10,
                    ["decimals"] = 2
                });
                if (Math.Abs((sliderASet["value"]?.ToObject<double>() ?? 0) - 3.5) > 0.001)
                {
                    throw new InvalidOperationException("First slider value was not set to 3.5.");
                }

                var sliderBSet = GhSetParameterValue(new JObject
                {
                    ["instance_id"] = sliderBId,
                    ["value"] = 4.5,
                    ["min"] = 0,
                    ["max"] = 10,
                    ["decimals"] = 2
                });
                if (Math.Abs((sliderBSet["value"]?.ToObject<double>() ?? 0) - 4.5) > 0.001)
                {
                    throw new InvalidOperationException("Second slider value was not set to 4.5.");
                }
            });

            Record("gh_connect_components", () =>
            {
                var first = GhConnectComponents(new JObject
                {
                    ["source_instance_id"] = sliderAId,
                    ["target_instance_id"] = addId,
                    ["target_input_index"] = 0
                });
                if (first["target_id"]?.ToString() != addId)
                {
                    throw new InvalidOperationException("First slider was not connected to the Addition input.");
                }

                var second = GhConnectComponents(new JObject
                {
                    ["source_instance_id"] = sliderBId,
                    ["target_instance_id"] = addId,
                    ["target_input_index"] = 1
                });
                if (second["target_id"]?.ToString() != addId)
                {
                    throw new InvalidOperationException("Second slider was not connected to the Addition input.");
                }

                var third = GhConnectComponents(new JObject
                {
                    ["source_instance_id"] = addId,
                    ["source_output_index"] = 0,
                    ["target_instance_id"] = panelId
                });
                if (third["target_id"]?.ToString() != panelId)
                {
                    throw new InvalidOperationException("Addition output was not connected to the Panel.");
                }
            });

            Record("gh_layout_components", () =>
            {
                var layout = GhLayoutComponents(new JObject
                {
                    ["component_ids"] = new JArray { sliderAId, sliderBId, addId, panelId },
                    ["start_position"] = new JArray { 40, 40 },
                    ["x_spacing"] = 220,
                    ["y_spacing"] = 90,
                    ["recompute"] = true
                });
                if ((layout["layout_count"]?.ToObject<int>() ?? 0) != 4)
                {
                    throw new InvalidOperationException("Grasshopper layout did not position the expected test objects.");
                }
            });

            Record("gh_run_solution", () =>
            {
                var solution = GhRunSolution(new JObject { ["expire_all"] = true });
                if (solution["success"]?.ToObject<bool>() != true)
                {
                    throw new InvalidOperationException(solution["message"]?.ToString() ?? "Grasshopper solution failed.");
                }
            });

            Record("gh_get_parameter_value", () =>
            {
                JObject ReadAdditionValue()
                {
                    return GhGetParameterValue(new JObject
                    {
                        ["instance_id"] = addId,
                        ["output_index"] = 0,
                        ["max_items"] = 5
                    });
                }

                double? FirstValue(JObject value)
                {
                    var values = value["values"] as JArray;
                    var items = values != null && values.Count > 0 ? values[0]?["items"] as JArray : null;
                    return items != null && items.Count > 0 ? items[0]?.ToObject<double>() : null;
                }

                var value = ReadAdditionValue();
                var firstValue = FirstValue(value);
                if (!firstValue.HasValue)
                {
                    GhExpireSolution(new JObject
                    {
                        ["component_ids"] = new JArray { addId },
                        ["expire_downstream"] = true,
                        ["recompute"] = true
                    });
                    GhRunSolution(new JObject { ["expire_all"] = true });
                    RhinoApp.Wait();
                    value = ReadAdditionValue();
                    firstValue = FirstValue(value);
                }

                if (!firstValue.HasValue || Math.Abs(firstValue.Value - 8.0) > 0.001)
                {
                    var info = GhGetComponentInfo(new JObject { ["instance_id"] = addId });
                    throw new InvalidOperationException(
                        $"Expected Addition output 8.0, got {firstValue?.ToString() ?? "no value"}. " +
                        $"Raw value: {value.ToString(Newtonsoft.Json.Formatting.None)}. " +
                        $"Component info: {info.ToString(Newtonsoft.Json.Formatting.None)}.");
                }
            });

            Record("gh_get_canvas_state", () =>
            {
                var state = GhGetCanvasState(new JObject
                {
                    ["include_connections"] = true,
                    ["include_values"] = true,
                    ["max_items"] = 5
                });
                if ((state["object_count"]?.ToObject<int>() ?? 0) < createdIds.Count)
                {
                    throw new InvalidOperationException("Canvas state did not include the created Grasshopper test objects.");
                }
            });

            Record("gh_update_component", () =>
            {
                var updated = GhUpdateComponent(new JObject
                {
                    ["instance_id"] = addId,
                    ["new_nickname"] = "Sum",
                    ["position"] = new JArray { 240, 80 },
                    ["preview"] = false
                });
                if (updated["nickname"]?.ToString() != "Sum")
                {
                    throw new InvalidOperationException("Component nickname was not updated.");
                }
            });

            Record("gh_expire_solution", () =>
            {
                var expired = GhExpireSolution(new JObject
                {
                    ["component_ids"] = new JArray { addId },
                    ["recompute"] = true
                });
                if ((expired["expired_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("No Grasshopper objects were expired.");
                }
            });

            Record("gh_disconnect_components", () =>
            {
                var disconnected = GhDisconnectComponents(new JObject
                {
                    ["target_instance_id"] = addId,
                    ["target_input_index"] = 0,
                    ["disconnect_all"] = true
                });
                if ((disconnected["disconnected_count"]?.ToObject<int>() ?? 0) < 1)
                {
                    throw new InvalidOperationException("No Grasshopper connections were disconnected.");
                }
            });

            Record("gh_delete_component", () =>
            {
                var deleteTarget = GhAddComponent(new JObject
                {
                    ["component_name"] = "Panel",
                    ["nickname"] = "Trash",
                    ["position"] = new JArray { 620, 40 },
                    ["content"] = "Delete target"
                });
                AddCreatedId(deleteTarget);
                var deleteTargetId = deleteTarget["instance_id"]?.ToString();
                if (string.IsNullOrEmpty(deleteTargetId))
                {
                    throw new InvalidOperationException("Delete test target did not return an instance_id.");
                }

                var deleted = GhDeleteComponent(new JObject { ["instance_id"] = deleteTargetId });
                createdIds.Remove(deleteTargetId);
                if (deleted["deleted_id"]?.ToString() != deleteTargetId)
                {
                    throw new InvalidOperationException("Grasshopper delete did not return the expected deleted_id.");
                }
            });

            Record("gh_panel_display_options", () =>
            {
                static void Expect(bool condition, string what)
                {
                    if (!condition) throw new InvalidOperationException(what);
                }
                static bool SizeIs(JToken size, double width, double height) =>
                    size is JArray a && a.Count == 2
                    && Math.Abs(a[0].ToObject<double>() - width) < 0.5
                    && Math.Abs(a[1].ToObject<double>() - height) < 0.5;
                static bool Refused(Action action)
                {
                    try { action(); return false; }
                    catch (ArgumentException) { return true; }
                }

                var added = GhAddComponent(new JObject
                {
                    ["component_name"] = "Panel",
                    ["nickname"] = "MCPPanelOptions",
                    ["position"] = new JArray { 620, 420 },
                    ["size"] = new JArray { 300, 60 },
                    ["draw_paths"] = false,
                    ["draw_indices"] = false
                });
                AddCreatedId(added);
                string id = added["instance_id"]!.ToString();
                Expect(SizeIs(added["size"], 300, 60), "gh_add_component did not report the Panel size it was given.");

                var info = GhGetComponentInfo(new JObject { ["instance_id"] = id });
                Expect(SizeIs(info["size"], 300, 60), "A Panel created with size [300, 60] reports " + info["size"]);
                Expect(info["draw_paths"]?.ToObject<bool>() == false, "draw_paths set on creation was not applied.");
                Expect(info["draw_indices"]?.ToObject<bool>() == false, "draw_indices set on creation was not applied.");

                var resized = GhUpdateComponent(new JObject { ["instance_id"] = id, ["size"] = new JArray { 220, 80 } });
                info = GhGetComponentInfo(new JObject { ["instance_id"] = id });
                Expect(SizeIs(resized["size"], 220, 80) && SizeIs(info["size"], 220, 80), "Resizing a Panel did not take: " + info["size"]);
                Expect(
                    Math.Abs(info["position"]![0]!.ToObject<double>() - 620) < 0.5
                    && Math.Abs(info["position"]![1]!.ToObject<double>() - 420) < 0.5,
                    "Resizing a Panel moved it to " + info["position"]);
                Expect(info["draw_paths"]?.ToObject<bool>() == false, "Resizing a Panel changed draw_paths.");

                GhUpdateComponent(new JObject { ["instance_id"] = id, ["draw_paths"] = true });
                info = GhGetComponentInfo(new JObject { ["instance_id"] = id });
                Expect(info["draw_paths"]?.ToObject<bool>() == true, "draw_paths alone was not a valid update.");
                Expect(SizeIs(info["size"], 220, 80), "Setting draw_paths changed the Panel size.");

                Expect(
                    Refused(() => GhUpdateComponent(new JObject { ["instance_id"] = id, ["size"] = new JArray { 0, 60 } })),
                    "A Panel size with a zero was accepted.");
                Expect(
                    Refused(() => GhUpdateComponent(new JObject { ["instance_id"] = sliderAId, ["size"] = new JArray { 300, 60 } })),
                    "size was accepted on a Number Slider.");
                Expect(
                    Refused(() => GhAddComponent(new JObject { ["component_name"] = "Number Slider", ["draw_indices"] = true })),
                    "draw_indices was accepted when creating a Number Slider.");
            });

            Record("gh_layout_no_overlap", () =>
            {
                // Default Panels are 100 tall, more than the default row pitch of 90.
                var ids = new JArray();
                for (int i = 0; i < 3; i++)
                {
                    var panel = GhAddComponent(new JObject
                    {
                        ["component_name"] = "Panel",
                        ["nickname"] = "MCPLayoutPanel" + i,
                        ["position"] = new JArray { 900 + 10 * i, 600 + 10 * i }
                    });
                    AddCreatedId(panel);
                    ids.Add(panel["instance_id"]!.ToString());
                }

                GhLayoutComponents(new JObject
                {
                    ["component_ids"] = ids,
                    ["start_position"] = new JArray { 900, 600 }
                });

                var ghDoc = GetActiveGrasshopperDocument();
                var bounds = ids
                    .Select(id => ghDoc.FindObject(new Guid(id.ToString()), true))
                    .Select(obj =>
                    {
                        obj.Attributes.ExpireLayout();
                        obj.Attributes.PerformLayout();
                        return obj.Attributes.Bounds;
                    })
                    .ToList();
                for (int a = 0; a < bounds.Count; a++)
                {
                    for (int b = a + 1; b < bounds.Count; b++)
                    {
                        if (bounds[a].IntersectsWith(bounds[b]))
                        {
                            throw new InvalidOperationException(
                                $"Laid-out Panels {a} and {b} overlap: {bounds[a]} and {bounds[b]}.");
                        }
                    }
                }
            });

            if (visualMode)
            {
                RecordPass("gh_clear_canvas", "Skipped in visual mode so the Grasshopper test graph remains inspectable.");
            }
            else if (initialObjectCount == 0)
            {
                Record("gh_clear_canvas", () =>
                {
                    var expectedMinimum = createdIds.Count;
                    var cleared = GhClearCanvas(new JObject
                    {
                        ["include_groups"] = true,
                        ["recompute"] = false
                    });
                    if ((cleared["deleted_count"]?.ToObject<int>() ?? 0) < expectedMinimum)
                    {
                        throw new InvalidOperationException("Grasshopper clear canvas did not remove the expected test objects.");
                    }
                    createdIds.Clear();
                });
            }
            else
            {
                RecordPass("gh_clear_canvas", "Skipped because the active Grasshopper canvas was not empty before the test.");
            }
        }
        finally
        {
            if (!visualMode && createdIds.Count > 0)
            {
                foreach (var id in createdIds)
                {
                    try
                    {
                        GhDeleteComponent(new JObject { ["instance_id"] = id });
                    }
                    catch
                    {
                        // Ignore cleanup errors so the original test failure is preserved.
                    }
                }
            }
            else if (visualMode)
            {
                RhinoApp.WriteLine("Visual mode: Grasshopper test objects left on canvas for inspection");
                RedrawGrasshopperCanvas(new System.Drawing.PointF(260, 90));
                RhinoApp.Wait();
            }
        }

        return results;
    }
}
