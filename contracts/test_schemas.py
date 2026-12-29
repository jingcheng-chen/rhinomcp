#!/usr/bin/env python3
"""
Test script to validate JSON schemas and example payloads.

Run with: python3 contracts/test_schemas.py
"""

import json
import sys
from pathlib import Path

try:
    import jsonschema
    from jsonschema import Draft202012Validator
except ImportError:
    print("Please install jsonschema: pip install jsonschema")
    sys.exit(1)

CONTRACTS_DIR = Path(__file__).parent


def load_schema_with_refs(schema_path: str) -> dict:
    """
    Load a JSON schema and inline all $ref references to common/definitions.json.
    This avoids complex ref resolution issues.
    """
    with open(CONTRACTS_DIR / schema_path) as f:
        schema = json.load(f)

    # Load common definitions
    with open(CONTRACTS_DIR / "common" / "definitions.json") as f:
        definitions = json.load(f)

    # Add definitions to schema
    if "$defs" not in schema:
        schema["$defs"] = {}

    # Merge common definitions
    for key, value in definitions.get("$defs", {}).items():
        schema["$defs"][f"common_{key}"] = value

    # Replace refs to common/definitions.json with local refs
    schema_str = json.dumps(schema)
    schema_str = schema_str.replace("../common/definitions.json#/$defs/", "#/$defs/common_")
    schema = json.loads(schema_str)

    return schema


def validate(schema_path: str, instance: dict) -> bool:
    """Validate an instance against a schema."""
    try:
        schema = load_schema_with_refs(schema_path)
        validator = Draft202012Validator(schema)

        errors = list(validator.iter_errors(instance))
        if errors:
            print(f"  FAIL: {schema_path}")
            for error in errors[:3]:  # Show first 3 errors
                print(f"    - {error.message}")
            return False

        print(f"  PASS: {schema_path}")
        return True
    except Exception as e:
        print(f"  ERROR: {schema_path} - {e}")
        return False


def test_create_object_commands():
    """Test create_object command schemas."""
    print("\n=== Testing create_object commands ===")

    valid_examples = [
        # POINT
        {"type": "POINT", "params": {"x": 0, "y": 0, "z": 0}},
        # LINE
        {"type": "LINE", "params": {"start": [0, 0, 0], "end": [1, 1, 1]}},
        # BOX
        {"type": "BOX", "params": {"width": 1.0, "length": 2.0, "height": 3.0}},
        # BOX with optional fields
        {
            "type": "BOX",
            "name": "MyBox",
            "color": [255, 0, 0],
            "params": {"width": 1.0, "length": 2.0, "height": 3.0},
            "translation": [10, 0, 0]
        },
        # SPHERE
        {"type": "SPHERE", "params": {"radius": 5.0}},
        # CIRCLE
        {"type": "CIRCLE", "params": {"center": [0, 0, 0], "radius": 2.5}},
        # CURVE with explicit degree
        {"type": "CURVE", "params": {"points": [[0, 0, 0], [1, 1, 0], [2, 0, 0]], "degree": 2}},
        # CURVE relying on default degree (3 points -> handler clamps to degree 2)
        {"type": "CURVE", "params": {"points": [[0, 0, 0], [1, 1, 0], [2, 0, 0]]}},
        # CURVE with 4 points and default degree (-> 3)
        {"type": "CURVE", "params": {"points": [[0, 0, 0], [1, 1, 0], [2, 0, 0], [3, 0, 0]]}},
        # CYLINDER
        {"type": "CYLINDER", "params": {"radius": 1.0, "height": 5.0, "cap": True}},
        # CYLINDER without cap (defaults to true)
        {"type": "CYLINDER", "params": {"radius": 1.0, "height": 5.0}},
        # CONE
        {"type": "CONE", "params": {"radius": 2.0, "height": 4.0}},
    ]

    all_passed = True
    for i, example in enumerate(valid_examples):
        obj_type = example.get("type", "?")
        print(f"  Testing {obj_type}...", end=" ")
        if not validate("commands/create_object.json", example):
            all_passed = False

    return all_passed


def test_modify_object_commands():
    """Test modify_object command schemas."""
    print("\n=== Testing modify_object commands ===")

    valid_examples = [
        {"id": "12345678-1234-1234-1234-123456789012"},
        {"name": "MyObject"},
        {"id": "12345678-1234-1234-1234-123456789012", "new_name": "RenamedObject"},
        {"name": "MyObject", "new_color": [0, 255, 0]},
        {"id": "12345678-1234-1234-1234-123456789012", "translation": [1, 2, 3]},
        {"name": "Box1", "rotation": [0, 0, 1.57], "scale": [2, 2, 2]},
    ]

    all_passed = True
    for example in valid_examples:
        if not validate("commands/modify_object.json", example):
            all_passed = False

    return all_passed


def test_delete_object_commands():
    """Test delete_object command schemas."""
    print("\n=== Testing delete_object commands ===")

    valid_examples = [
        {"id": "12345678-1234-1234-1234-123456789012"},
        {"name": "MyObject"},
        {"all": True},
    ]

    all_passed = True
    for example in valid_examples:
        if not validate("commands/delete_object.json", example):
            all_passed = False

    return all_passed


def test_select_objects_commands():
    """Test select_objects command schemas."""
    print("\n=== Testing select_objects commands ===")

    valid_examples = [
        {"filters": {}},
        {"filters": {"name": ["Object1", "Object2"]}},
        {"filters": {"color": [255, 0, 0]}},
        {"filters": {"name": ["Box"], "category": ["furniture"]}, "filters_type": "and"},
        {"filters": {"category": ["walls", "floors"]}, "filters_type": "or"},
    ]

    all_passed = True
    for example in valid_examples:
        if not validate("commands/select_objects.json", example):
            all_passed = False

    return all_passed


def test_selection_and_listing_filter_schemas():
    """select_objects filters gain ids, layer, type, hidden and locked;
    get_objects gains ids, selected_only, include_hidden and include_locked."""
    print("\n=== Testing selection and listing filters ===")
    guid = "12345678-1234-1234-1234-123456789012"

    valid = [
        ("commands/select_objects.json", {"filters": {"ids": [guid]}}),
        ("commands/select_objects.json", {"filters": {"layer": "Furniture::Chairs"}}),
        ("commands/select_objects.json", {"filters": {"type": "BREP"}}),
        ("commands/select_objects.json", {"filters": {"type": ["CURVE", "LINE"]}}),
        ("commands/select_objects.json", {"filters": {"hidden": True}}),
        ("commands/select_objects.json", {"filters": {"locked": False}}),
        ("commands/select_objects.json", {
            "filters": {"layer": "Walls", "type": "EXTRUSION", "locked": False,
                        "name": ["Wall1"], "category": ["structure"]},
            "filters_type": "and"}),
        ("commands/select_objects.json", {
            "filters": {"ids": [guid], "hidden": True}, "filters_type": "or"}),
        ("commands/get_objects.json", {"ids": [guid]}),
        ("commands/get_objects.json", {"selected_only": True}),
        ("commands/get_objects.json", {"include_hidden": True, "include_locked": False}),
        ("commands/get_objects.json", {
            "selected_only": True, "layer_filter": "Walls", "type_filter": "CURVE",
            "include_hidden": False, "include_locked": True, "ids": [guid]}),
        ("responses/get_objects_result.json", {
            "objects": [], "total_matching": 0, "offset": 0, "limit": 50, "has_more": False,
            "filters": {"layer": "Walls", "id_count": 2, "selected_only": True,
                        "include_hidden": True, "include_locked": False}}),
    ]
    invalid = [
        ("commands/select_objects.json", {"filters": {"ids": "not-a-list"}}, "select ids not an array"),
        ("commands/select_objects.json", {"filters": {"ids": ["nope"]}}, "select ids not GUIDs"),
        ("commands/select_objects.json", {"filters": {"layer": ["Walls"]}}, "select layer as list"),
        ("commands/select_objects.json", {"filters": {"type": "TEAPOT"}}, "select unknown type"),
        ("commands/select_objects.json", {"filters": {"type": []}}, "select empty type list"),
        ("commands/select_objects.json", {"filters": {"hidden": "yes"}}, "select hidden not boolean"),
        ("commands/select_objects.json", {"filters": {"locked": 1}}, "select locked not boolean"),
        ("commands/get_objects.json", {"ids": guid}, "get ids not an array"),
        ("commands/get_objects.json", {"ids": ["nope"]}, "get ids not GUIDs"),
        ("commands/get_objects.json", {"selected_only": "true"}, "selected_only not boolean"),
        ("commands/get_objects.json", {"include_hidden": 1}, "include_hidden not boolean"),
        ("commands/get_objects.json", {"include_locked": None}, "include_locked not boolean"),
        ("commands/get_objects.json", {"hidden": True}, "get_objects unknown field"),
    ]

    all_passed = True
    for path, example in valid:
        if not validate(path, example):
            all_passed = False
    for path, example, description in invalid:
        schema = load_schema_with_refs(path)
        if list(Draft202012Validator(schema).iter_errors(example)):
            print(f"  CORRECTLY REJECTED: {description}")
        else:
            print(f"  INCORRECTLY ACCEPTED: {description}")
            all_passed = False
    return all_passed


def test_layer_commands():
    """Test layer command schemas."""
    print("\n=== Testing layer commands ===")

    all_passed = True

    # create_layer
    print("  create_layer:")
    create_examples = [
        {},
        {"name": "Layer 1"},
        {"name": "Layer 2", "color": [100, 150, 200]},
        {"name": "Sublayer", "parent": "Parent Layer"},
    ]
    for example in create_examples:
        if not validate("commands/create_layer.json", example):
            all_passed = False

    # delete_layer
    print("  delete_layer:")
    delete_examples = [
        {"name": "Layer 1"},
        {"guid": "12345678-1234-1234-1234-123456789012"},
    ]
    for example in delete_examples:
        if not validate("commands/delete_layer.json", example):
            all_passed = False

    # get_or_set_current_layer
    print("  get_or_set_current_layer:")
    layer_examples = [
        {},
        {"name": "Default"},
        {"guid": "12345678-1234-1234-1234-123456789012"},
    ]
    for example in layer_examples:
        if not validate("commands/get_or_set_current_layer.json", example):
            all_passed = False

    return all_passed


def test_new_commands():
    """Positive cases for the commands added in the schema-coverage pass."""
    print("\n=== Testing newly added command schemas ===")

    GUID = "12345678-1234-1234-1234-123456789012"
    cases = [
        ("commands/boolean_union.json", {"object_ids": [GUID, GUID]}),
        ("commands/boolean_difference.json", {"base_id": GUID, "subtract_ids": [GUID]}),
        ("commands/boolean_intersection.json", {"object_ids": [GUID, GUID]}),
        ("commands/boolean_union.json", {"object_ids": [GUID, GUID], "dry_run": True}),
        ("commands/boolean_difference.json", {"base_id": GUID, "subtract_ids": [GUID], "dry_run": True}),
        ("commands/boolean_intersection.json", {"object_ids": [GUID, GUID], "dry_run": True}),
        ("commands/create_objects.json", {"Box1": {"type": "BOX", "params": {"width": 1, "length": 1, "height": 1}}}),
        ("commands/execute_rhinocommon_csharp_code.json", {"code": "doc.Objects.AddPoint(0,0,0);"}),
        ("commands/execute_rhinocommon_csharp_code.json", {"code": "x", "validate_only": True, "rollback_on_error": True}),
        ("commands/extrude_curve.json", {"curve_id": GUID, "direction": [0, 0, 10]}),
        ("commands/create_planar_region.json", {"outer_curve_id": GUID, "inner_curve_ids": []}),
        ("commands/loft.json", {"curve_ids": [GUID, GUID]}),
        ("commands/loft.json", {"curve_ids": [GUID, GUID], "cap_planar_ends": True}),
        ("commands/modify_objects.json", {"objects": [{"id": GUID, "new_name": "X"}]}),
        ("commands/offset_curve.json", {"curve_id": GUID, "distance": 1.5}),
        ("commands/pipe.json", {"curve_id": GUID, "radius": 0.5}),
        ("commands/sweep1.json", {"rail_id": GUID, "profile_ids": [GUID]}),
        ("commands/get_object_attributes.json", {"id": GUID}),
        ("commands/update_object_attributes.json", {"id": GUID, "user_strings": {"PartNo": "A-100", "Count": 3}}),
        ("commands/update_object_attributes.json", {"name": "Box1", "layer": "Default", "visible": True}),
        ("commands/update_object_attributes.json", {"id": GUID, "delete_user_strings": ["PartNo"]}),
        ("commands/update_object_attributes.json", {"id": GUID, "material_index": -1}),
        ("commands/analyze_objects.json", {"id": GUID}),
        ("commands/analyze_objects.json", {"object_ids": [GUID]}),
        ("commands/analyze_objects.json", {"selected": True}),
        ("commands/measure_objects.json", {"object_ids": [GUID, GUID]}),
        ("commands/section_profile.json", {"id": GUID, "plane": {"axis": "Z", "value": 0}}),
        ("commands/section_profile.json", {"object_ids": [GUID], "plane": {"origin": [0, 0, 0], "normal": [0, 0, 1]}}),
        ("commands/section_profile.json", {"selected": True, "profile": {"axis": "X", "count": 10}}),
        ("commands/section_profile.json", {"name": "Wall", "profile": {"axis": "Z", "count": 5, "start": 0, "end": 30}}),
        ("commands/gh_create_document.json", {"new_if_missing": True, "make_active": True, "open_canvas": True}),
        ("commands/gh_get_document_info.json", {}),
        ("commands/gh_search_components.json", {"query": "addition", "limit": 10}),
        ("commands/gh_batch_search_components.json", {"queries": ["Circle", "Number Slider"], "max_matches": 5}),
        ("commands/gh_list_component_categories.json", {}),
        ("commands/gh_get_available_components.json", {"category": "Curve", "include_description": True, "limit": 25}),
        ("commands/gh_get_component_type_info.json", {"name": "Circle"}),
        ("commands/gh_batch_get_component_type_info.json", {"components": [{"name": "Circle"}, {"guid": GUID}]}),
        ("commands/gh_get_graph.json", {"graph_id": "TestGraph", "include_values": True, "max_items": 5}),
        ("commands/gh_clear_graph.json", {"graph_id": "TestGraph", "include_groups": True, "recompute": False}),
        ("commands/gh_list_components.json", {"category": "Curve", "limit": 20}),
        ("commands/gh_get_component_info.json", {"instance_id": GUID}),
        ("commands/gh_get_canvas_state.json", {"include_connections": True, "include_values": False, "max_items": 5}),
        ("commands/gh_capture_preview.json", {"viewport": "perspective", "width": 800, "height": 600, "graph_id": "TestGraph", "padding_factor": 1.2}),
        ("commands/gh_capture_preview.json", {"targets": ["roof"], "isolate": True}),
        ("commands/gh_run_solution.json", {"expire_all": True}),
        ("commands/gh_expire_solution.json", {"component_ids": [GUID], "recompute": True}),
        ("commands/gh_build_graph.json", {
            "components": [
                {"alias": "slider_a", "component_name": "Number Slider", "nickname": "A", "value": 3.5, "min": 0, "max": 10},
                {"alias": "add", "component_name": "Addition", "nickname": "Add"},
                {"alias": "by_guid", "component_guid": GUID, "nickname": "ByGuid"}
            ],
            "connections": [{"source": "slider_a", "target": "add", "target_input_index": 0}],
            "values": [
                {"target": "slider_a", "value": 4.0, "decimals": 1},
                {"target": "add", "value": 2.0, "input_name": "B"}
            ],
            "preview_updates": {"enabled": False},
            "preview_policy": {"mode": "only", "targets": ["add"], "scope": ["slider_a", "add"]},
            "groups": [
                {"name": "Controls", "targets": ["slider_a"], "color": [180, 220, 255]},
                {"name": "Translucent", "targets": ["add"], "color": [180, 220, 255, 120]}
            ],
            "layout": {"enabled": True, "start_position": [40, 40], "x_spacing": 220, "max_columns": 6},
            "graph_id": "TestGraph",
            "recompute": True,
            "rollback_on_error": True,
            "open_canvas": True
        }),
        ("commands/gh_add_component.json", {"component_guid": GUID, "nickname": "ByGuid"}),
        # Panel size and display options, on every command that creates or updates a Panel.
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": [300, 60], "draw_paths": False, "draw_indices": True}),
        ("commands/gh_update_component.json", {"instance_id": GUID, "size": [300.5, 60]}),
        ("commands/gh_update_component.json", {"nickname": "Notes", "draw_paths": False}),
        ("commands/gh_update_component.json", {"nickname": "Notes", "draw_indices": False}),
        ("commands/gh_build_graph.json", {"components": [
            {"alias": "p", "component_name": "Panel", "content": "hi", "size": [300, 60], "draw_paths": True, "draw_indices": False}
        ]}),
        ("commands/gh_mutate_graph.json", {"operations": [
            {"op": "create", "alias": "p", "component_name": "Panel", "size": [300, 60]},
            {"op": "update", "target": "p", "size": [200, 40], "draw_paths": False, "draw_indices": False}
        ]}),
        ("commands/gh_mutate_graph.json", {
            "graph_id": "TestGraph",
            "operations": [
                {"op": "create", "alias": "height", "component_name": "Number Slider", "value": 8, "min": 0, "max": 20, "role": "control"},
                {"op": "create", "alias": "by_guid", "guid": GUID},
                {"op": "update", "target": "cylinder", "preview": False},
                {"op": "connect", "source": "height", "target": "cap", "target_input_index": 0},
                {"op": "recompute"}
            ],
            "preview_policy": {"mode": "only", "targets": ["cap"]},
            "groups": [{"name": "Output", "targets": ["cap"], "color": [180, 220, 255]}],
            "layout": {"enabled": True, "targets": ["height", "cap"], "max_columns": 6},
            "verify": {
                "run_solution": True,
                "expect_no_runtime_warnings": True,
                "outputs": [{
                    "target": "cap",
                    "output_index": 0,
                    "expect_count_min": 1,
                    "expect_count_exact": 1,
                    "expect_type": "Brep",
                    "expect_all_type": "Brep",
                    "expect_all_solid": True
                }]
            },
            "fail_on_verification_error": True,
            "recompute": True,
            "rollback_on_error": True,
            "open_canvas": True
        }),
        ("commands/gh_mutate_graph.json", {
            "graph_id": "ExistingGraph",
            "operations": [
                {"op": "disconnect", "source": GUID, "source_output_name": "G", "target": GUID, "target_input_name": "L"},
                {"op": "create", "alias": "flatten_inserted", "component_name": "Flatten Tree", "nickname": "Flatten"},
                {"op": "connect", "source": GUID, "source_output_name": "G", "target": "flatten_inserted"},
                {"op": "connect", "source": "flatten_inserted", "target": GUID, "target_input_name": "L"},
                {"op": "recompute"}
            ],
            "layout": {"enabled": True, "targets": [GUID, "flatten_inserted"], "max_columns": 4},
            "recompute": True,
            "rollback_on_error": True
        }),
        ("commands/gh_add_component.json", {"component_name": "Number Slider", "position": [20, 40], "nickname": "Radius", "value": 5, "min": 0, "max": 10}),
        ("commands/gh_delete_component.json", {"nickname": "Radius"}),
        ("commands/gh_layout_components.json", {"component_ids": [GUID], "start_position": [40, 40], "x_spacing": 220, "y_spacing": 90, "recompute": True}),
        ("commands/gh_connect_components.json", {"source_instance_id": GUID, "source_output_index": 0, "target_instance_id": GUID, "target_input_name": "Radius"}),
        ("commands/gh_disconnect_components.json", {"target_instance_id": GUID, "target_input_index": 0, "disconnect_all": True}),
        ("commands/gh_set_parameter_value.json", {"nickname": "Radius", "value": 7.5, "input_index": 0}),
        ("commands/gh_set_parameter_value.json", {"nickname": "Rail", "value": {"kind": "rhino_id", "id": GUID}}),
        ("commands/gh_set_preview_enabled.json", {"enabled": False}),
        ("commands/gh_get_parameter_value.json", {"instance_id": GUID, "output_index": 0, "max_items": 10}),
        ("commands/gh_update_component.json", {"instance_id": GUID, "new_nickname": "Radius2", "position": [100, 200], "preview": False}),
        ("commands/gh_clear_canvas.json", {"include_groups": True, "recompute": False}),
        ("commands/gh_bake.json", {"instance_id": GUID, "output_index": 0, "layer": "Default"}),
        ("commands/gh_bake.json", {"nickname": "Ribs", "output_name": "C", "layer": "Level 1::Ribs", "name": "Rib", "color": [200, 40, 0]}),
        ("commands/gh_save_document.json", {"path": "/Users/ada/Models/ribs.gh"}),
        ("commands/gh_save_document.json", {"path": "C:\\Models\\ribs.GH", "overwrite": True}),
        ("commands/undo.json", {}),
        ("commands/undo.json", {"steps": 3}),
        ("commands/redo.json", {}),
    ]

    all_passed = True
    for path, example in cases:
        if not validate(path, example):
            all_passed = False
    return all_passed


def test_other_commands():
    """Test other command schemas."""
    print("\n=== Testing other commands ===")

    all_passed = True

    # execute_rhinoscript_python_code
    print("  execute_rhinoscript_python_code:")
    if not validate("commands/execute_rhinoscript_python_code.json", {"code": "print('hello')"}):
        all_passed = False

    # get_document_summary
    print("  get_document_summary:")
    if not validate("commands/get_document_summary.json", {}):
        all_passed = False

    # get_objects
    print("  get_objects:")
    if not validate("commands/get_objects.json", {}):
        all_passed = False
    if not validate("commands/get_objects.json", {"limit": 100, "offset": 0}):
        all_passed = False
    if not validate("commands/get_objects.json", {"layer_filter": "Default", "type_filter": "CURVE"}):
        all_passed = False

    # get_selected_objects_info
    print("  get_selected_objects_info:")
    if not validate("commands/get_selected_objects_info.json", {}):
        all_passed = False

    # get_object_info
    print("  get_object_info:")
    if not validate("commands/get_object_info.json", {"id": "12345678-1234-1234-1234-123456789012"}):
        all_passed = False
    if not validate("commands/get_object_info.json", {"name": "MyObject"}):
        all_passed = False

    # run_command
    print("  run_command:")
    if not validate("commands/run_command.json", {"command": "_Box 0,0,0 10,10,10"}):
        all_passed = False
    if not validate("commands/run_command.json", {"command": "_SelAll", "echo": True}):
        all_passed = False

    # get_commands
    print("  get_commands:")
    if not validate("commands/get_commands.json", {}):
        all_passed = False
    if not validate("commands/get_commands.json", {"filter": "boolean", "loaded_only": False}):
        all_passed = False

    return all_passed


def test_responses():
    """Test response schemas."""
    print("\n=== Testing response schemas ===")

    all_passed = True

    # Object info
    print("  object_info:")
    object_info = {
        "id": "12345678-1234-1234-1234-123456789012",
        "name": "MyBox",
        "type": "BOX",
        "layer": "Default",
        "material": "-1",
        "color": {"r": 255, "g": 0, "b": 0},
        "bounding_box": [[-1, -1, -1], [1, 1, 1]],
        "geometry": {}
    }
    if not validate("responses/object_info.json", object_info):
        all_passed = False

    # Select result
    print("  select_result:")
    select_result = {"count": 5}
    if not validate("responses/select_result.json", {"count": 2, "matched": 3}):
        all_passed = False
    if not validate("responses/select_result.json", select_result):
        all_passed = False

    # Delete result
    print("  delete_result:")
    delete_result = {"id": "12345678-1234-1234-1234-123456789012", "name": "Deleted", "deleted": True}
    if not validate("responses/delete_result.json", delete_result):
        all_passed = False
    # Deleting an unnamed object reports the "(unnamed)" fallback, never null.
    # name is typed as a string, so a null is a regression: it made deleting a
    # nameless object fail response validation under strict mode.
    unnamed_delete = {"id": "12345678-1234-1234-1234-123456789012", "name": "(unnamed)", "deleted": True}
    if not validate("responses/delete_result.json", unnamed_delete):
        all_passed = False
    delete_validator = Draft202012Validator(load_schema_with_refs("responses/delete_result.json"))
    null_name = {"id": "12345678-1234-1234-1234-123456789012", "name": None, "deleted": True}
    if not list(delete_validator.iter_errors(null_name)):
        print("  FAIL: delete_result accepted a null name")
        all_passed = False
    else:
        print("  delete_result rejects a null name")

    # Execute script result
    print("  execute_script_result:")
    script_result = {"success": True, "output": "Hello from Rhino"}
    if not validate("responses/execute_script_result.json", script_result):
        all_passed = False

    # Capabilities (describe_capabilities). The command list and perception flags
    # may be empty; the shape must still hold.
    print("  capabilities:")
    capabilities = {
        "version": "0.3.2",
        "command_count": 3,
        "commands": [
            {"name": "boolean_union", "read_only": False, "supports_dry_run": True},
            {"name": "create_object", "read_only": False, "supports_dry_run": False},
            {"name": "get_objects", "read_only": True, "supports_dry_run": False},
        ],
        "perception": {
            "description": "Mutating commands accept opt-in envelope flags.",
            "envelope_flags": [
                {"flag": "include_delta", "attaches": "_delta",
                 "description": "Attaches a change-delta."},
                {"flag": "include_health", "attaches": "_health",
                 "description": "Attaches a geometry-health report."},
            ],
        },
    }
    if not validate("responses/capabilities.json", capabilities):
        all_passed = False
    minimal_caps = {"version": "0", "command_count": 0, "commands": [],
                    "perception": {"description": "none", "envelope_flags": []}}
    if not validate("responses/capabilities.json", minimal_caps):
        all_passed = False
    # supports_dry_run is optional: a plugin older than the flag omits it, and its
    # answer still has to validate. A client reads absent as false, which is the
    # same fail-closed verdict the schema's optionality encodes.
    legacy_caps = {
        "version": "0.3.1",
        "command_count": 1,
        "commands": [{"name": "boolean_union", "read_only": False}],
        "perception": {"description": "none", "envelope_flags": []},
    }
    if not validate("responses/capabilities.json", legacy_caps):
        all_passed = False
    caps_validator = Draft202012Validator(load_schema_with_refs("responses/capabilities.json"))
    bad_caps = [
        # a command missing read_only
        {"version": "0.3.2", "command_count": 1, "commands": [{"name": "x"}],
         "perception": {"description": "d", "envelope_flags": []}},
        # read_only not a boolean
        {"version": "0.3.2", "command_count": 1, "commands": [{"name": "x", "read_only": "yes"}],
         "perception": {"description": "d", "envelope_flags": []}},
        # supports_dry_run not a boolean
        {"version": "0.3.2", "command_count": 1,
         "commands": [{"name": "x", "read_only": False, "supports_dry_run": "yes"}],
         "perception": {"description": "d", "envelope_flags": []}},
        # unknown top-level field
        {"version": "0.3.2", "command_count": 0, "commands": [],
         "perception": {"description": "d", "envelope_flags": []}, "extra": 1},
        # missing perception
        {"version": "0.3.2", "command_count": 0, "commands": []},
        # envelope flag missing attaches
        {"version": "0.3.2", "command_count": 0, "commands": [],
         "perception": {"description": "d", "envelope_flags": [{"flag": "include_delta", "description": "d"}]}},
    ]
    for bad in bad_caps:
        if not list(caps_validator.iter_errors(bad)):
            print(f"  FAIL: capabilities accepted invalid payload {bad}")
            all_passed = False
    print("  capabilities negatives correctly rejected")

    # Layer info
    print("  layer_info:")
    layer_info = {
        "id": "12345678-1234-1234-1234-123456789012",
        "name": "Default",
        "color": {"r": 0, "g": 0, "b": 0},
        "parent": "00000000-0000-0000-0000-000000000000"
    }
    if not validate("responses/layer_info.json", layer_info):
        all_passed = False

    # Object attributes
    print("  object_attributes:")
    object_attributes = {
        "id": "12345678-1234-1234-1234-123456789012",
        "name": "MyBox",
        "type": "BOX",
        "layer": {
            "index": 0,
            "id": "12345678-1234-1234-1234-123456789012",
            "name": "Default",
            "full_path": "Default",
        },
        "color": {"r": 255, "g": 0, "b": 0},
        "color_source": "ColorFromObject",
        "material_index": -1,
        "material_source": "MaterialFromLayer",
        "visible": True,
        "locked": False,
        "hidden": False,
        "normal": True,
        "user_strings": {"PartNo": "A-100"},
    }
    if not validate("responses/object_attributes.json", object_attributes):
        all_passed = False

    # Analyze objects
    print("  analyze_objects_result:")
    analyze_result = {
        "object_count": 1,
        "analyses": [
            {
                "id": "12345678-1234-1234-1234-123456789012",
                "name": "Line1",
                "type": "LINE",
                "layer": "Default",
                "valid": True,
                "validity_log": None,
                "bounding_box": [[0, 0, 0], [10, 0, 0]],
                "bbox_dimensions": [10, 0, 0],
                "metrics": {
                    "length": 10,
                    "is_closed": False,
                    "start_point": [0, 0, 0],
                    "end_point": [10, 0, 0],
                },
            }
        ],
    }
    if not validate("responses/analyze_objects_result.json", analyze_result):
        all_passed = False

    # Change delta (perception). created/deleted may be empty (a delete creates
    # nothing), so the schema must accept empty arrays.
    print("  change_delta:")
    GUID = "12345678-1234-1234-1234-123456789012"
    delta_created = {
        "created_count": 1,
        "deleted_count": 0,
        "count_before": 0,
        "count_after": 1,
        "created_ids": [GUID],
        "deleted_ids": [],
        "truncated": False,
    }
    if not validate("responses/change_delta.json", delta_created):
        all_passed = False
    # Truncated shape: counts present, id arrays omitted, truncated true.
    delta_truncated = {
        "created_count": 5000,
        "deleted_count": 0,
        "count_before": 0,
        "count_after": 5000,
        "truncated": True,
    }
    if not validate("responses/change_delta.json", delta_truncated):
        all_passed = False

    # Negative: the schema must actually constrain (not be vacuously permissive).
    delta_schema = load_schema_with_refs("responses/change_delta.json")
    delta_validator = Draft202012Validator(delta_schema)
    bad_deltas = [
        # bad guid in an id list
        {"created_count": 1, "deleted_count": 0, "count_before": 0, "count_after": 1,
         "created_ids": ["not-a-guid"], "deleted_ids": [], "truncated": False},
        # unknown field
        {"created_count": 0, "deleted_count": 0, "count_before": 0, "count_after": 0,
         "truncated": False, "modified_count": 3},
        # missing required truncated
        {"created_count": 0, "deleted_count": 0, "count_before": 0, "count_after": 0},
        # missing required count
        {"created_count": 0, "deleted_count": 0, "count_after": 0, "truncated": False},
    ]
    for bad in bad_deltas:
        if not list(delta_validator.iter_errors(bad)):
            print(f"  FAIL: change_delta accepted invalid payload {bad}")
            all_passed = False
    print("  change_delta negatives correctly rejected")

    # Change health (perception). A clean write has an empty issues array; an
    # invalid write lists each bad object with its validity reason.
    print("  change_health:")
    health_clean = {
        "checked_count": 3,
        "invalid_count": 0,
        "issues": [],
        "truncated": False,
    }
    if not validate("responses/change_health.json", health_clean):
        all_passed = False
    health_issue = {
        "checked_count": 2,
        "invalid_count": 1,
        "issues": [{"id": GUID, "reason": "Line points are coincident."}],
        "truncated": False,
    }
    if not validate("responses/change_health.json", health_issue):
        all_passed = False

    # Negative: the schema must actually constrain.
    health_schema = load_schema_with_refs("responses/change_health.json")
    health_validator = Draft202012Validator(health_schema)
    bad_healths = [
        # bad guid in an issue
        {"checked_count": 1, "invalid_count": 1,
         "issues": [{"id": "not-a-guid", "reason": "x"}], "truncated": False},
        # issue missing its reason
        {"checked_count": 1, "invalid_count": 1,
         "issues": [{"id": GUID}], "truncated": False},
        # issue carrying an unknown field
        {"checked_count": 1, "invalid_count": 1,
         "issues": [{"id": GUID, "reason": "x", "severity": "high"}], "truncated": False},
        # unknown top-level field
        {"checked_count": 0, "invalid_count": 0, "issues": [], "truncated": False,
         "warnings": 2},
        # missing required issues array
        {"checked_count": 0, "invalid_count": 0, "truncated": False},
    ]
    for bad in bad_healths:
        if not list(health_validator.iter_errors(bad)):
            print(f"  FAIL: change_health accepted invalid payload {bad}")
            all_passed = False
    print("  change_health negatives correctly rejected")
    # Measure result
    print("  measure_result:")
    measure_result = {
        "object_a": GUID,
        "object_b": GUID,
        "clash": False,
        "intersection_count": 0,
        "bbox_gap": 3.5,
        "method": "brep",
    }
    if not validate("responses/measure_result.json", measure_result):
        all_passed = False
    # Negative: an unknown method and a missing field must be rejected.
    measure_schema = load_schema_with_refs("responses/measure_result.json")
    measure_validator = Draft202012Validator(measure_schema)
    bad_measures = [
        {"object_a": GUID, "object_b": GUID, "clash": False,
         "intersection_count": 0, "bbox_gap": 1.0, "method": "voxel"},
        {"object_a": GUID, "object_b": GUID, "clash": False,
         "intersection_count": 0, "method": "brep"},
    ]
    for bad in bad_measures:
        if not list(measure_validator.iter_errors(bad)):
            print(f"  FAIL: measure_result accepted invalid payload {bad}")
            all_passed = False
    print("  measure_result negatives correctly rejected")
    # Section profile (plane mode and profile mode)
    print("  section_profile_result:")
    section_plane = {
        "mode": "plane",
        "object_count": 1,
        "plane": {"origin": [0, 0, 0], "normal": [0, 0, 1]},
        "total_section_area": 6.0,
        "total_loop_count": 2,
        "profiles": [
            {
                "id": GUID,
                "name": "Tube",
                "type": "BREP",
                "section_area": 6.0,
                "loop_count": 2,
                "loops": [
                    {"closed": True, "perimeter": 12.0, "area": 8.0, "centroid": [0, 0, 0], "is_hole": False},
                    {"closed": True, "perimeter": 6.0, "area": 2.0, "centroid": [0, 0, 0], "is_hole": True}
                ],
            }
        ],
    }
    if not validate("responses/section_profile_result.json", section_plane):
        all_passed = False
    section_open = {
        "mode": "plane",
        "object_count": 1,
        "plane": {"origin": [0, 0, 0], "normal": [0, 0, 1]},
        "total_section_area": 0.0,
        "total_loop_count": 1,
        "profiles": [
            {
                "id": GUID,
                "name": "Shell",
                "type": "SURFACE",
                "section_area": 0.0,
                "loop_count": 1,
                "loops": [{"closed": False, "perimeter": 4.0, "area": None, "centroid": None, "is_hole": False}],
            }
        ],
    }
    if not validate("responses/section_profile_result.json", section_open):
        all_passed = False
    section_curve = {
        "mode": "profile",
        "object_count": 1,
        "axis": "Z",
        "count": 3,
        "sections": [
            {"position": -1.0, "total_section_area": 8.0, "loop_count": 1},
            {"position": 0.0, "total_section_area": 8.0, "loop_count": 1},
            {"position": 1.0, "total_section_area": 8.0, "loop_count": 1},
        ],
    }
    if not validate("responses/section_profile_result.json", section_curve):
        all_passed = False

    # Negative: a plane-mode response missing profiles, and a profile-mode
    # response missing sections, must both be rejected by the mode if/then.
    section_schema = load_schema_with_refs("responses/section_profile_result.json")
    section_validator = Draft202012Validator(section_schema)
    bad_sections = [
        {"mode": "plane", "object_count": 1,
         "plane": {"origin": [0, 0, 0], "normal": [0, 0, 1]},
         "total_section_area": 0.0, "total_loop_count": 0},  # missing profiles
        {"mode": "profile", "object_count": 1, "axis": "Z", "count": 3},  # missing sections
        {"mode": "plane", "object_count": 1,
         "plane": {"origin": [0, 0, 0], "normal": [0, 0, 1]},
         "total_section_area": 0.0, "total_loop_count": 0, "profiles": [], "bogus": 1},  # unknown field
    ]
    for bad in bad_sections:
        if not list(section_validator.iter_errors(bad)):
            print(f"  FAIL: section_profile_result accepted invalid payload {bad}")
            all_passed = False
    print("  section_profile_result negatives correctly rejected")

    # Boolean result: one schema, two shapes discriminated by dry_run.
    print("  boolean_result:")
    committed = {
        "result_ids": ["12345678-1234-1234-1234-123456789012"],
        "count": 1,
        "message": "Boolean union created 1 object(s)",
    }
    if not validate("responses/boolean_result.json", committed):
        all_passed = False
    preview_solid = {
        "dry_run": True,
        "would_succeed": True,
        "count": 1,
        "results": [
            {"valid": True, "is_solid": True, "volume": 1500.0, "area": 800.0,
             "bounding_box": [[0, 0, 0], [15, 10, 10]]}
        ],
        "message": "Boolean union would create 1 object(s)",
    }
    if not validate("responses/boolean_result.json", preview_solid):
        all_passed = False
    # An invalid predicted result carries a reason and, because mass-property
    # compute can fail on a bad brep, omits both volume and area.
    preview_invalid = {
        "dry_run": True,
        "would_succeed": True,
        "count": 1,
        "results": [
            {"valid": False, "reason": "brep is not manifold", "is_solid": False,
             "bounding_box": [[0, 0, 0], [1, 1, 1]]}
        ],
        "message": "Boolean difference would create 1 object(s)",
    }
    if not validate("responses/boolean_result.json", preview_invalid):
        all_passed = False

    boolean_schema = load_schema_with_refs("responses/boolean_result.json")
    boolean_validator = Draft202012Validator(boolean_schema)
    bad_booleans = [
        {"count": 1, "message": "x"},  # committed shape missing result_ids
        {"dry_run": True, "count": 1, "results": [], "message": "x"},  # preview missing would_succeed
        {"dry_run": True, "would_succeed": True, "count": 1, "message": "x",
         "results": [{"valid": True, "is_solid": True, "area": 1.0,
                      "volume": "lots", "bounding_box": [[0, 0, 0], [1, 1, 1]]}]},  # volume wrong type
        {"result_ids": ["12345678-1234-1234-1234-123456789012"], "count": 1,
         "message": "x", "bogus": 1},  # committed shape unknown field
        {"dry_run": True, "would_succeed": True, "count": 1, "message": "x",
         "results": [{"valid": True, "bounding_box": [[0, 0, 0], [1, 1, 1]]}]},  # preview result missing is_solid
    ]
    for bad in bad_booleans:
        if not list(boolean_validator.iter_errors(bad)):
            print(f"  FAIL: boolean_result accepted invalid payload {bad}")
            all_passed = False
    print("  boolean_result negatives correctly rejected")

    return all_passed


def test_invalid_examples():
    """Test that invalid examples are rejected."""
    print("\n=== Testing invalid examples (should fail) ===")

    invalid_examples = [
        # Missing required field
        ("commands/create_object.json", {"type": "BOX"}, "Missing params"),
        ("commands/create_object.json", {"params": {"width": 1}}, "Missing type"),
        # Invalid type enum
        ("commands/create_object.json", {"type": "INVALID", "params": {}}, "Invalid type"),
        # Missing code
        ("commands/execute_rhinoscript_python_code.json", {}, "Missing code"),
        # Missing run_command.command
        ("commands/run_command.json", {}, "run_command missing command"),
        ("commands/run_command.json", {"command": ""}, "run_command empty command"),
        # Unknown property on get_commands
        ("commands/get_commands.json", {"bogus": 1}, "get_commands unknown field"),
        # delete_object: all=false is meaningless and must be rejected
        ("commands/delete_object.json", {"all": False}, "delete_object all=false"),
        # delete_object: unknown properties rejected
        ("commands/delete_object.json", {"id": "12345678-1234-1234-1234-123456789012", "bogus": 1}, "delete_object unknown field"),
        # delete_object: mixed selectors (id + all) — ambiguous, would silently delete-all
        ("commands/delete_object.json", {"id": "12345678-1234-1234-1234-123456789012", "all": True}, "delete_object mixed id+all"),
        ("commands/delete_object.json", {"name": "Box1", "all": True}, "delete_object mixed name+all"),
        # create_object: params discriminated by type — sphere params on a BOX must fail
        ("commands/create_object.json", {"type": "BOX", "params": {"radius": 1}}, "create_object BOX with sphere params"),
        # create_object: PIPE removed from enum (use the dedicated `pipe` tool instead)
        ("commands/create_object.json", {"type": "PIPE", "params": {"curve_id": "x", "radius": 1}}, "create_object PIPE removed"),
        # create_object: top-level additionalProperties: false
        ("commands/create_object.json", {"type": "BOX", "params": {"width": 1, "length": 1, "height": 1}, "bogus": 1}, "create_object unknown top-level field"),
        # New schemas reject obvious mistakes
        ("commands/boolean_union.json", {"object_ids": ["only-one"]}, "boolean_union not enough ids (and bad GUID)"),
        ("commands/boolean_union.json", {"object_ids": ["12345678-1234-1234-1234-123456789012", "12345678-1234-1234-1234-123456789012"], "dry_run": "yes"}, "boolean_union dry_run not boolean"),
        ("commands/boolean_difference.json", {"base_id": "12345678-1234-1234-1234-123456789012", "subtract_ids": ["12345678-1234-1234-1234-123456789012"], "dry_run": 1}, "boolean_difference dry_run not boolean"),
        ("commands/boolean_intersection.json", {"object_ids": ["12345678-1234-1234-1234-123456789012", "12345678-1234-1234-1234-123456789012"], "dry_run": "no"}, "boolean_intersection dry_run not boolean"),
        ("commands/extrude_curve.json", {"curve_id": "12345678-1234-1234-1234-123456789012", "direction": [0, 0, 0]}, "extrude_curve zero direction"),
        ("commands/create_planar_region.json", {}, "create_planar_region missing outer curve"),
        ("commands/create_planar_region.json", {"outer_curve_id": "12345678-1234-1234-1234-123456789012", "inner_curve_ids": ["12345678-1234-1234-1234-123456789013", "12345678-1234-1234-1234-123456789013"]}, "create_planar_region duplicate inner ids"),
        ("commands/create_planar_region.json", {"outer_curve_id": "12345678-1234-1234-1234-123456789012", "delete_sources": True}, "create_planar_region unreviewed delete option"),
        ("commands/pipe.json", {"curve_id": "12345678-1234-1234-1234-123456789012", "radius": 0}, "pipe non-positive radius"),
        ("commands/undo.json", {"steps": 0}, "undo zero steps"),
        ("commands/loft.json", {"curve_ids": ["12345678-1234-1234-1234-123456789012"]}, "loft single curve"),
        ("commands/modify_objects.json", {"objects": [{"new_name": "X"}]}, "modify_objects no selector"),
        ("commands/modify_objects.json", {"objects": [{"id": "12345678-1234-1234-1234-123456789012"}], "all": False}, "modify_objects all=false"),
        ("commands/offset_curve.json", {"curve_id": "12345678-1234-1234-1234-123456789012", "distance": 0}, "offset_curve zero distance"),
        ("commands/get_object_attributes.json", {"id": "12345678-1234-1234-1234-123456789012", "bogus": 1}, "get_object_attributes unknown field"),
        ("commands/update_object_attributes.json", {"id": "12345678-1234-1234-1234-123456789012"}, "update_object_attributes no update fields"),
        ("commands/update_object_attributes.json", {"id": "12345678-1234-1234-1234-123456789012", "visible": False, "locked": True}, "update_object_attributes hidden and locked"),
        ("commands/update_object_attributes.json", {"id": "12345678-1234-1234-1234-123456789012", "user_strings": {"": "bad"}}, "update_object_attributes empty user string key"),
        ("commands/update_object_attributes.json", {"id": "12345678-1234-1234-1234-123456789012", "user_strings": {"nested": {"bad": True}}}, "update_object_attributes nested user string value"),
        ("commands/analyze_objects.json", {}, "analyze_objects no selector"),
        ("commands/analyze_objects.json", {"object_ids": []}, "analyze_objects empty object_ids"),
        ("commands/analyze_objects.json", {"id": "12345678-1234-1234-1234-123456789012", "selected": True}, "analyze_objects mixed selectors"),
        ("commands/analyze_objects.json", {"selected": False}, "analyze_objects selected=false"),
        ("commands/measure_objects.json", {"object_ids": ["12345678-1234-1234-1234-123456789012"]}, "measure_objects needs two ids"),
        ("commands/measure_objects.json", {"object_ids": ["12345678-1234-1234-1234-123456789012", "12345678-1234-1234-1234-123456789012", "12345678-1234-1234-1234-123456789012"]}, "measure_objects too many ids"),
        ("commands/measure_objects.json", {"object_ids": ["not-a-guid", "12345678-1234-1234-1234-123456789012"]}, "measure_objects bad guid"),
        ("commands/measure_objects.json", {"object_ids": ["12345678-1234-1234-1234-123456789012", "12345678-1234-1234-1234-123456789012"], "bogus": 1}, "measure_objects unknown field"),
        ("commands/section_profile.json", {"plane": {"axis": "Z", "value": 0}}, "section_profile no selector"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012"}, "section_profile no cut"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "plane": {"axis": "Z", "value": 0}, "profile": {"axis": "Z", "count": 3}}, "section_profile both cuts"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "plane": {"axis": "Z", "value": 0, "origin": [0, 0, 0], "normal": [0, 0, 1]}}, "section_profile mixed plane forms"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "plane": {"axis": "Q", "value": 0}}, "section_profile bad axis"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "profile": {"axis": "Z", "count": 1}}, "section_profile profile count too low"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "profile": {"axis": "Z", "count": 200}}, "section_profile profile count too high"),
        ("commands/section_profile.json", {"id": "12345678-1234-1234-1234-123456789012", "plane": {"axis": "Z", "value": 0}, "bogus": 1}, "section_profile unknown field"),
        ("commands/gh_create_document.json", {"template_path": "example.gh"}, "gh_create_document unknown field"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": [300]}, "panel size with one number"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": [300, 0]}, "panel size with a zero"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": [-300, 60]}, "panel size with a negative"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": ["300", "60"]}, "panel size as strings"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "size": [300, 60, 10]}, "panel size with three numbers"),
        ("commands/gh_add_component.json", {"component_name": "Panel", "draw_paths": "yes"}, "panel draw_paths not a boolean"),
        ("commands/gh_update_component.json", {"instance_id": "12345678-1234-1234-1234-123456789012", "size": [300, 0]}, "gh_update_component panel size with a zero"),
        ("commands/gh_update_component.json", {"instance_id": "12345678-1234-1234-1234-123456789012", "draw_indices": 1}, "gh_update_component draw_indices not a boolean"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "p", "component_name": "Panel", "size": [300]}]}, "gh_build_graph panel size with one number"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "p", "component_name": "Panel", "panel_size": [300, 60]}]}, "gh_build_graph unknown panel key"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "update", "target": "p", "size": [0, 60]}]}, "gh_mutate_graph panel size with a zero"),
        ("commands/gh_batch_search_components.json", {"queries": []}, "gh_batch_search_components empty queries"),
        ("commands/gh_get_component_type_info.json", {}, "gh_get_component_type_info missing selector"),
        ("commands/gh_batch_get_component_type_info.json", {"components": []}, "gh_batch_get_component_type_info empty components"),
        ("commands/gh_batch_get_component_type_info.json", {"components": [{"name": ""}]}, "gh_batch_get_component_type_info empty name"),
        ("commands/gh_get_graph.json", {}, "gh_get_graph missing graph_id"),
        ("commands/gh_get_graph.json", {"graph_id": ""}, "gh_get_graph empty graph_id"),
        ("commands/gh_clear_graph.json", {}, "gh_clear_graph missing graph_id"),
        ("commands/gh_clear_graph.json", {"graph_id": "", "recompute": True}, "gh_clear_graph empty graph_id"),
        ("commands/gh_get_component_info.json", {}, "gh_get_component_info missing selector"),
        ("commands/gh_get_canvas_state.json", {"max_items": -1}, "gh_get_canvas_state negative max_items"),
        ("commands/gh_capture_preview.json", {"targets": []}, "gh_capture_preview empty targets"),
        ("commands/gh_capture_preview.json", {"width": 50}, "gh_capture_preview too narrow"),
        ("commands/gh_capture_preview.json", {"padding_factor": 0.5}, "gh_capture_preview bad padding"),
        ("commands/gh_run_solution.json", {"timeout_ms": 1000}, "gh_run_solution unknown timeout field"),
        ("commands/gh_build_graph.json", {"components": []}, "gh_build_graph empty components"),
        ("commands/gh_build_graph.json", {"components": [{"component_name": "Addition"}]}, "gh_build_graph component missing alias"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add"}]}, "gh_build_graph component missing selector"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "1bad", "component_name": "Addition"}]}, "gh_build_graph bad alias"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "connections": [{"source": "add"}]}, "gh_build_graph connection missing target"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "layout": {"x_spacing": 0}}, "gh_build_graph bad layout spacing"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "layout": {"max_columns": 0}}, "gh_build_graph bad layout max_columns"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "open_canvas": "yes"}, "gh_build_graph open_canvas not boolean"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "groups": [{"name": "G", "members": ["add"]}]}, "gh_build_graph group members instead of targets"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "values": [{"value": 2}]}, "gh_build_graph value update missing target"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "values": [{"target": "add", "value": 2, "target_input_index": 0}]}, "gh_build_graph value update wrong nested input-index key"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "values": [{"target": "add", "value": 2, "input_index": -1}]}, "gh_build_graph value update negative input index"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "values": [{"target": "add", "value": 2, "input_name": ""}]}, "gh_build_graph value update empty input name"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "groups": [{"name": "G", "color": [1, 2, 3, 4, 5]}]}, "gh_build_graph group color with five values"),
        ("commands/gh_build_graph.json", {"components": [{"alias": "add", "component_name": "Addition"}], "preview_policy": {"mode": "only"}}, "gh_build_graph preview policy missing targets"),
        ("commands/gh_mutate_graph.json", {"operations": []}, "gh_mutate_graph empty operations"),
        ("commands/gh_mutate_graph.json", {"operations": [{"target": "x"}]}, "gh_mutate_graph op missing op"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "rename", "target": "x"}]}, "gh_mutate_graph bad op"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "create", "alias": "bad alias", "component_name": "Panel"}]}, "gh_mutate_graph bad alias"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "update", "target": "x"}], "preview_policy": {"mode": "show"}}, "gh_mutate_graph preview policy missing targets"),
        ("commands/gh_set_preview_enabled.json", {}, "gh_set_preview_enabled missing enabled"),
        ("commands/gh_set_preview_enabled.json", {"enabled": "off"}, "gh_set_preview_enabled enabled not boolean"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "update", "target": "x"}], "layout": {"max_columns": 0}}, "gh_mutate_graph bad layout max_columns"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "update", "target": "x"}], "open_canvas": "yes"}, "gh_mutate_graph open_canvas not boolean"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "update", "target": "x"}], "verify": {"outputs": []}}, "gh_mutate_graph empty verify outputs"),
        ("commands/gh_mutate_graph.json", {"operations": [{"op": "recompute"}], "fail_on_verification_error": "yes"}, "gh_mutate_graph fail_on_verification_error not boolean"),
        ("commands/gh_add_component.json", {"position": [10, 20]}, "gh_add_component missing component selector"),
        ("commands/gh_add_component.json", {"component_name": "Circle", "position": [1, 2, 3]}, "gh_add_component bad position"),
        ("commands/gh_delete_component.json", {}, "gh_delete_component missing selector"),
        ("commands/gh_layout_components.json", {"component_ids": []}, "gh_layout_components empty component_ids"),
        ("commands/gh_layout_components.json", {"x_spacing": 0}, "gh_layout_components zero x spacing"),
        ("commands/gh_layout_components.json", {"start_position": [1, 2, 3]}, "gh_layout_components bad start position"),
        ("commands/gh_connect_components.json", {"source_instance_id": "bad", "target_instance_id": "12345678-1234-1234-1234-123456789012"}, "gh_connect_components bad source guid"),
        ("commands/gh_disconnect_components.json", {"disconnect_all": True}, "gh_disconnect_components missing target"),
        ("commands/gh_disconnect_components.json", {"target_instance_id": "12345678-1234-1234-1234-123456789012"}, "gh_disconnect_components missing source when not disconnect_all"),
        ("commands/gh_set_parameter_value.json", {"nickname": "Radius"}, "gh_set_parameter_value missing value"),
        ("commands/gh_get_parameter_value.json", {"nickname": "Radius", "output_index": -1}, "gh_get_parameter_value negative output"),
        ("commands/gh_update_component.json", {"instance_id": "12345678-1234-1234-1234-123456789012"}, "gh_update_component no updates"),
        ("commands/gh_clear_canvas.json", {"confirm": True}, "gh_clear_canvas unknown field"),
        ("commands/gh_bake.json", {"nickname": "Ribs"}, "gh_bake missing layer"),
        ("commands/gh_bake.json", {"layer": "Default"}, "gh_bake missing component"),
        ("commands/gh_bake.json", {"nickname": "Ribs", "layer": "Default", "color": [1, 2]}, "gh_bake short color"),
        ("commands/gh_save_document.json", {"path": "/Users/ada/Models/ribs.ghx"}, "gh_save_document other extension"),
        ("commands/gh_save_document.json", {"overwrite": True}, "gh_save_document missing path"),
    ]

    all_rejected = True
    for schema_path, example, description in invalid_examples:
        try:
            schema = load_schema_with_refs(schema_path)
            validator = Draft202012Validator(schema)
            errors = list(validator.iter_errors(example))

            if errors:
                print(f"  CORRECTLY REJECTED: {description}")
            else:
                print(f"  INCORRECTLY ACCEPTED: {description}")
                all_rejected = False
        except Exception as e:
            print(f"  ERROR checking {description}: {e}")
            all_rejected = False

    return all_rejected


def test_contract_synchronization_across_tiers():
    """All three tiers must agree on the set of command names:

    - protocol.json command.type enum
    - Python: every send_command("<name>", ...) call in the tool wrappers
    - C#: every [McpCommand("<name>")] attribute in the plugin

    A mismatch means an LLM client can call a tool that the plugin doesn't
    understand, or a plugin handler that nothing routes to.
    """
    import re

    print("\n=== Testing contract sync across tiers ===")
    repo_root = CONTRACTS_DIR.parent

    with open(CONTRACTS_DIR / "protocol.json") as f:
        protocol = json.load(f)
    protocol_cmds = set(protocol["$defs"]["command"]["properties"]["type"]["enum"])

    # Python tools: scrape send_command("<name>") calls. We accept the
    # simple positional form because every wrapper uses it.
    py_pat = re.compile(
        r"""(?:send_command|_send|send_grasshopper_command)\(\s*["']([a-z_][a-z0-9_]*)["']"""
    )
    py_cmds: set[str] = set()
    tools_dir = repo_root / "server" / "src" / "rhinomcp" / "tools"
    for p in tools_dir.glob("*.py"):
        if p.name.startswith("_"):
            continue
        py_cmds.update(py_pat.findall(p.read_text()))

    # C# handlers: scrape [McpCommand("<name>")] attribute usages.
    cs_pat = re.compile(r'\[McpCommand\(\s*"([a-z_][a-z0-9_]*)"')
    cs_cmds: set[str] = set()
    funcs_dir = repo_root / "plugin" / "Functions"
    for p in funcs_dir.glob("*.cs"):
        cs_cmds.update(cs_pat.findall(p.read_text()))

    all_passed = True

    py_missing = sorted(py_cmds - protocol_cmds)
    if py_missing:
        print(f"  FAIL: Python wraps commands not in protocol enum: {py_missing}")
        all_passed = False

    cs_missing_in_protocol = sorted(cs_cmds - protocol_cmds)
    if cs_missing_in_protocol:
        print(f"  FAIL: C# handles commands not in protocol enum: {cs_missing_in_protocol}")
        all_passed = False

    protocol_missing_in_cs = sorted(protocol_cmds - cs_cmds)
    if protocol_missing_in_cs:
        print(f"  FAIL: protocol commands without a C# [McpCommand] handler: {protocol_missing_in_cs}")
        all_passed = False

    # Python-vs-C# is implicit (each checked against protocol), but call it
    # out for the most useful failure message.
    py_unhandled = sorted(py_cmds - cs_cmds)
    if py_unhandled:
        print(f"  FAIL: Python wrappers without a C# handler: {py_unhandled}")
        all_passed = False

    # Protocol-vs-Python: a command added to protocol.json + C# but missing
    # a Python wrapper would silently be unreachable from MCP clients.
    protocol_missing_in_py = sorted(protocol_cmds - py_cmds)
    if protocol_missing_in_py:
        print(f"  FAIL: protocol commands without a Python wrapper: {protocol_missing_in_py}")
        all_passed = False

    if all_passed:
        print(f"  PASS: {len(protocol_cmds)} commands in sync across protocol, Python, C#")
    return all_passed


def test_schema_coverage_against_protocol():
    """Every command in the protocol envelope must have a schema file in commands/."""
    print("\n=== Testing schema coverage matches protocol enum ===")

    with open(CONTRACTS_DIR / "protocol.json") as f:
        protocol = json.load(f)
    commands_in_protocol = set(protocol["$defs"]["command"]["properties"]["type"]["enum"])

    commands_dir = CONTRACTS_DIR / "commands"
    schema_files = {p.stem for p in commands_dir.glob("*.json")}

    missing_schemas = sorted(commands_in_protocol - schema_files)
    orphan_schemas = sorted(schema_files - commands_in_protocol)
    # capture_viewport / get_or_set_current_layer-style fixtures are still valid orphans
    # only if they sit in the enum — anything left over is genuinely orphaned.

    if missing_schemas:
        print(f"  FAIL: commands without schemas: {missing_schemas}")
    if orphan_schemas:
        print(f"  WARN: schema files without a protocol enum entry: {orphan_schemas}")

    if not missing_schemas:
        print(f"  PASS: all {len(commands_in_protocol)} protocol commands have schemas")
    return not missing_schemas


def test_protocol_envelope():
    """Test the {type, params} envelope from protocol.json against the dispatch table."""
    print("\n=== Testing protocol envelope ===")

    with open(CONTRACTS_DIR / "protocol.json") as f:
        protocol = json.load(f)
    envelope = protocol["$defs"]["command"]
    validator = Draft202012Validator(envelope)

    # Mirrors the C# dispatch table in plugin/RhinoMCPServer.cs.
    # Update both sides together when adding a command.
    expected_commands = [
        "create_object", "create_objects", "modify_object", "modify_objects",
        "delete_object", "get_object_info", "get_selected_objects_info",
        "get_object_attributes", "update_object_attributes",
        "analyze_objects", "measure_objects", "section_profile",
        "get_document_summary", "get_context", "get_objects", "select_objects",
        "create_layer", "delete_layer", "get_or_set_current_layer",
        "execute_rhinoscript_python_code", "execute_rhinocommon_csharp_code",
        "capture_viewport", "set_camera", "zoom_to", "undo", "redo",
        "begin_undo_group", "end_undo_group", "get_last_change_result",
        "save_document_copy",
        "boolean_union", "boolean_difference", "boolean_intersection",
        "loft", "extrude_curve", "create_planar_region", "sweep1", "offset_curve", "pipe",
        "extrude_profile", "array_linear", "contour_curves",
        "project_curve", "intersect_curves", "split_curve",
        "run_command", "get_commands",
        "gh_create_document",
        "gh_get_document_info", "gh_search_components",
        "gh_batch_search_components", "gh_list_component_categories",
        "gh_get_available_components", "gh_get_component_type_info",
        "gh_batch_get_component_type_info",
        "gh_get_graph", "gh_clear_graph",
        "gh_list_components", "gh_get_component_info",
        "gh_get_canvas_state", "gh_capture_preview", "gh_run_solution", "gh_expire_solution",
        "gh_build_graph", "gh_mutate_graph", "gh_add_component", "gh_delete_component", "gh_layout_components", "gh_connect_components",
        "gh_disconnect_components", "gh_set_parameter_value",
        "gh_get_parameter_value", "gh_update_component", "gh_clear_canvas",
        "gh_bake", "gh_save_document",
        "gh_set_preview_enabled",
    ]

    all_passed = True

    for cmd in expected_commands:
        envelope_msg = {"type": cmd, "params": {}}
        errors = list(validator.iter_errors(envelope_msg))
        if errors:
            print(f"  FAIL: '{cmd}' rejected by envelope ({errors[0].message})")
            all_passed = False
        else:
            print(f"  PASS: '{cmd}'")

    # Negative: unknown command type must be rejected
    unknown = {"type": "totally_made_up_command", "params": {}}
    errors = list(validator.iter_errors(unknown))
    if not errors:
        print("  FAIL: envelope accepted an unknown command type")
        all_passed = False
    else:
        print("  CORRECTLY REJECTED: unknown command type")

    return all_passed


def test_error_response():
    """errorResponse: optional closed-enum code and guidance; bare errors stay valid."""
    print("\n=== Testing error response envelope ===")
    with open(CONTRACTS_DIR / "protocol.json") as f:
        protocol = json.load(f)
    validator = Draft202012Validator(
        {"$ref": "#/$defs/errorResponse", "$defs": protocol["$defs"]}
    )
    valid = [
        ({"status": "error", "message": "Object not found"}, "bare status+message"),
        (
            {
                "status": "error",
                "message": "Object not found: 1234",
                "code": "not_found",
                "guidance": "List objects with get_objects to find a valid id.",
            },
            "code with guidance",
        ),
    ]
    for code in ("invalid_argument", "not_found", "unsupported",
                 "rhino_error", "timeout", "internal"):
        valid.append(({"status": "error", "message": "m", "code": code}, f"code {code}"))
    invalid = [
        ({"status": "error", "message": "m", "code": "oops"}, "code outside the enum"),
        ({"status": "error", "message": "m", "code": 404}, "numeric code"),
        ({"status": "error", "message": "m", "guidance": 1}, "non-string guidance"),
        ({"status": "error", "code": "not_found"}, "missing message"),
    ]
    all_passed = True
    for example, label in valid:
        errors = list(validator.iter_errors(example))
        if errors:
            print(f"  FAIL: {label} ({errors[0].message})")
            all_passed = False
        else:
            print(f"  PASS: {label}")
    for example, label in invalid:
        if list(validator.iter_errors(example)):
            print(f"  CORRECTLY REJECTED: {label}")
        else:
            print(f"  FAIL: accepted {label}")
            all_passed = False
    return all_passed


def test_sweep_planar_cap_schema():
    """Caps are optional booleans and remain independent from rail closure."""
    schema = load_schema_with_refs("commands/sweep1.json")
    validator = Draft202012Validator(schema)
    payload = {
        "rail_id": "00000000-0000-0000-0000-000000000001",
        "profile_ids": ["00000000-0000-0000-0000-000000000002"],
    }
    assert not list(validator.iter_errors(payload))
    assert schema["properties"]["cap_planar_ends"]["default"] is False
    for cap in (False, True):
        for closed in (False, True):
            assert not list(validator.iter_errors(
                {**payload, "cap_planar_ends": cap, "closed": closed}
            ))
    for invalid in (None, 0, 1, "true", [], {}):
        assert list(validator.iter_errors({**payload, "cap_planar_ends": invalid}))


def test_get_context_schema():
    """get_context takes no params and answers a bounded snapshot."""
    print("\n=== Testing get_context ===")
    all_passed = True

    command = Draft202012Validator(load_schema_with_refs("commands/get_context.json"))
    if list(command.iter_errors({})):
        print("  FAIL: get_context rejected empty params")
        all_passed = False
    if not list(command.iter_errors({"include_layers": True})):
        print("  FAIL: get_context accepted an unknown param")
        all_passed = False

    context = {
        "document_name": "chair.3dm",
        "document_path": "/Users/me/chair.3dm",
        "units": "Millimeters",
        "absolute_tolerance": 0.001,
        "angle_tolerance": 1.0,
        "current_layer": "Legs",
        "layer_count": 4,
        "object_count": 12,
        "hidden_object_count": 2,
        "objects_by_type": {"BREP": 8, "CURVE": 4},
        "selection_count": 1,
        "selected_ids": ["12345678-1234-1234-1234-123456789012"],
        "viewport": {
            "name": "Perspective",
            "projection": "perspective",
            "display_mode": "Shaded",
            "camera_location": [100.0, -100.0, 80.0],
            "camera_target": [0.0, 0.0, 0.0],
        },
        "scene_bounding_box": {"min": [0, 0, 0], "max": [10, 20, 30]},
        "grasshopper_definition_count": 0,
    }
    untitled_empty = {**context, "document_name": None, "document_path": None,
                      "object_count": 0, "objects_by_type": {}, "selection_count": 0,
                      "selected_ids": [], "scene_bounding_box": None,
                      "viewport": {**context["viewport"], "projection": "parallel"}}
    for good in (context, untitled_empty):
        if not validate("responses/get_context_result.json", good):
            all_passed = False

    result = Draft202012Validator(load_schema_with_refs("responses/get_context_result.json"))
    many_types = {f"T{i}": 1 for i in range(9)}
    bad_contexts = [
        ({k: v for k, v in context.items() if k != "viewport"}, "missing viewport"),
        ({**context, "objects_by_type": many_types}, "more than 8 types"),
        ({**context, "selected_ids": ["12345678-1234-1234-1234-123456789012"] * 21}, "more than 20 ids"),
        ({**context, "viewport": {**context["viewport"], "projection": "fisheye"}}, "unknown projection"),
        ({**context, "scene_bounding_box": {"min": [0, 0, 0]}}, "bbox missing max"),
        ({**context, "layer_hierarchy": []}, "hierarchy is not part of the context"),
    ]
    for bad, description in bad_contexts:
        if list(result.iter_errors(bad)):
            print(f"  CORRECTLY REJECTED: {description}")
        else:
            print(f"  INCORRECTLY ACCEPTED: {description}")
            all_passed = False

    return all_passed


def test_capture_viewport_schema():
    """capture_viewport: optional display mode, camera, framing and format;
    the response carries image plus metadata and allows JPEG."""
    print("\n=== Testing capture_viewport ===")
    all_passed = True
    ID = "12345678-1234-1234-1234-123456789012"

    command = Draft202012Validator(load_schema_with_refs("commands/capture_viewport.json"))
    good_commands = [
        ({}, "defaults"),
        ({"display_mode": "Wireframe"}, "display mode"),
        ({"camera_location": [10, -10, 5], "camera_target": [0, 0, 0], "lens_length": 35},
         "explicit camera"),
        ({"camera_target": [0, 0, 0]}, "target only"),
        ({"frame_object_ids": [ID]}, "frame on ids"),
        ({"frame_bbox": {"min": [0, 0, 0], "max": [1, 2, 3]}}, "frame on bbox"),
        ({"format": "jpeg", "width": 400, "height": 300}, "jpeg"),
        ({"format": "png"}, "png"),
        ({"isolate_object_ids": [ID], "zoom_to_fit": True}, "isolate and fit"),
    ]
    for payload, description in good_commands:
        if list(command.iter_errors(payload)):
            print(f"  FAIL: capture_viewport rejected {description}")
            all_passed = False
        else:
            print(f"  PASS: capture_viewport {description}")
    schema = load_schema_with_refs("commands/capture_viewport.json")
    props = schema["properties"]
    if (props["width"]["default"], props["height"]["default"], props["format"]["default"]) != (
        800, 600, "png"
    ):
        print("  FAIL: capture defaults changed")
        all_passed = False

    bad_commands = [
        ({"format": "gif"}, "unknown format"),
        ({"display_mode": ""}, "empty display mode"),
        ({"camera_location": [0, 0]}, "2D camera location"),
        ({"lens_length": 0}, "zero lens length"),
        ({"frame_object_ids": []}, "empty frame ids"),
        ({"frame_object_ids": ["not-a-guid"]}, "bad frame id"),
        ({"isolate_object_ids": []}, "empty isolate ids"),
        ({"isolate_object_ids": ["not-a-guid"]}, "bad isolate id"),
        ({"frame_bbox": {"min": [0, 0, 0]}}, "bbox missing max"),
        ({"frame_bbox": {"min": [0, 0, 0], "max": [1, 1, 1], "pad": 1}}, "bbox extra key"),
        ({"camera": [0, 0, 0]}, "unknown param"),
    ]
    for payload, description in bad_commands:
        if list(command.iter_errors(payload)):
            print(f"  CORRECTLY REJECTED: {description}")
        else:
            print(f"  INCORRECTLY ACCEPTED: {description}")
            all_passed = False

    result_schema = "responses/capture_viewport_result.json"
    capture = {
        "image_data": "iVBORw0KGgo=",
        "mime_type": "image/png",
        "width": 800,
        "height": 600,
        "viewport_name": "Perspective",
        "viewport_target": "active",
        "show_grid": True,
        "show_axes": True,
        "show_cplane_axes": False,
        "object_count": 3,
        "display_mode": "Shaded",
        "projection": "perspective",
        "camera_location": [100.0, -100.0, 100.0],
        "camera_target": [0.0, 0.0, 0.0],
        "camera_up": [0.0, 0.0, 1.0],
        "lens_length": 50.0,
        "scene_bounding_box": {"min": [0, 0, 0], "max": [10, 20, 30]},
        "visible_object_count": 2,
        "total_object_count": 3,
    }
    jpeg_empty = {**capture, "mime_type": "image/jpeg", "projection": "parallel",
                  "scene_bounding_box": None, "visible_object_count": 0,
                  "total_object_count": 0, "object_count": 0}
    for good in (capture, jpeg_empty):
        if not validate(result_schema, good):
            all_passed = False

    result = Draft202012Validator(load_schema_with_refs(result_schema))
    bad_results = [
        ({**capture, "mime_type": "image/gif"}, "unknown mime type"),
        ({**capture, "projection": "fisheye"}, "unknown projection"),
        ({**capture, "camera_up": [0, 1]}, "2D up vector"),
        ({**capture, "scene_bounding_box": {"min": [0, 0, 0]}}, "bbox missing max"),
        ({**capture, "visible_object_count": -1}, "negative visible count"),
    ]
    for bad, description in bad_results:
        if list(result.iter_errors(bad)):
            print(f"  CORRECTLY REJECTED: {description}")
        else:
            print(f"  INCORRECTLY ACCEPTED: {description}")
            all_passed = False

    return all_passed


def test_camera_schemas():
    """set_camera and zoom_to: params with examples, and the viewport-state result."""
    print("\n=== Testing camera commands ===")
    all_passed = True
    guid = "12345678-1234-1234-1234-123456789012"

    command_cases = [
        ("commands/set_camera.json", {"location": [10, -10, 10]}, True, "location only"),
        ("commands/set_camera.json", {
            "viewport": "Perspective", "location": [10, -10, 10], "target": [0, 0, 0],
            "up": [0, 0, 1], "lens_length": 50, "projection": "perspective",
        }, True, "every field"),
        ("commands/set_camera.json", {"projection": "parallel"}, True, "projection only"),
        ("commands/set_camera.json", {"viewport": "Top", "lens_length": 35}, True, "named viewport lens"),
        ("commands/set_camera.json", {}, False, "no parameters"),
        ("commands/set_camera.json", {"viewport": "Top"}, False, "viewport alone changes nothing"),
        ("commands/set_camera.json", {"projection": "fisheye"}, False, "unknown projection"),
        ("commands/set_camera.json", {"projection": "Perspective"}, False, "projection in the wrong case"),
        ("commands/set_camera.json", {"projection": 1}, False, "projection not a string"),
        ("commands/set_camera.json", {"lens_length": 0}, False, "zero lens length"),
        ("commands/set_camera.json", {"location": [1, 2]}, False, "two-component location"),
        ("commands/set_camera.json", {"location": [1, 2, 3], "fov": 40}, False, "unknown field"),
        ("commands/zoom_to.json", {"target": "all"}, True, "all"),
        ("commands/zoom_to.json", {"target": "selection", "viewport": "Top"}, True, "selection in Top"),
        ("commands/zoom_to.json", {"target": "object_ids", "object_ids": [guid]}, True, "object ids"),
        ("commands/zoom_to.json", {"target": "layer", "layer": "Legs"}, True, "layer"),
        ("commands/zoom_to.json", {}, False, "missing target"),
        ("commands/zoom_to.json", {"target": "everything"}, False, "unknown target"),
        ("commands/zoom_to.json", {"target": "object_ids"}, False, "object_ids without ids"),
        ("commands/zoom_to.json", {"target": "object_ids", "object_ids": []}, False, "empty ids"),
        ("commands/zoom_to.json", {"target": "object_ids", "object_ids": ["nope"]}, False, "malformed id"),
        ("commands/zoom_to.json", {"target": "layer"}, False, "layer without name"),
        ("commands/zoom_to.json", {"target": "all", "margin": 2}, False, "unknown field"),
    ]
    for path, example, should_pass, label in command_cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    state = {
        "viewport_name": "Perspective",
        "projection": "perspective",
        "camera_location": [10.0, -10.0, 10.0],
        "camera_target": [0.0, 0.0, 0.0],
        "camera_up": [0.0, 0.0, 1.0],
        "lens_length": 50.0,
    }
    zoomed = {**state, "bounding_box": {"min": [0, 0, 0], "max": [1, 2, 3]}, "object_count": 4}
    result_cases = [
        ("responses/set_camera_result.json", state, True, "viewport state"),
        ("responses/set_camera_result.json", {**state, "projection": "parallel"}, True, "parallel"),
        ("responses/set_camera_result.json",
         {k: v for k, v in state.items() if k != "camera_up"}, False, "missing camera_up"),
        ("responses/set_camera_result.json", {**state, "projection": "fisheye"}, False, "unknown projection"),
        ("responses/zoom_to_result.json", zoomed, True, "state plus framed box"),
        ("responses/zoom_to_result.json", state, False, "missing bounding box and count"),
        ("responses/zoom_to_result.json", {**zoomed, "object_count": -1}, False, "negative count"),
        ("responses/zoom_to_result.json",
         {**zoomed, "bounding_box": {"min": [0, 0, 0]}}, False, "box missing max"),
    ]
    for path, example, should_pass, label in result_cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    return all_passed


def test_undo_group_schemas():
    """begin_undo_group and end_undo_group: params with examples, and both results."""
    print("\n=== Testing undo group commands ===")
    all_passed = True

    command_cases = [
        ("commands/begin_undo_group.json", {"name": "Build chair frame"}, True, "name only"),
        ("commands/begin_undo_group.json", {"name": "Turn", "idle_timeout_seconds": 600}, True, "idle timeout"),
        ("commands/begin_undo_group.json", {"name": "Turn", "idle_timeout_seconds": 3600}, True, "longest idle timeout"),
        ("commands/begin_undo_group.json", {}, False, "missing name"),
        ("commands/begin_undo_group.json", {"name": ""}, False, "empty name"),
        ("commands/begin_undo_group.json", {"name": "   "}, False, "blank name"),
        ("commands/begin_undo_group.json", {"name": 3}, False, "name not a string"),
        ("commands/begin_undo_group.json", {"name": "Turn", "idle_timeout_seconds": 0}, False, "zero idle timeout"),
        ("commands/begin_undo_group.json", {"name": "Turn", "idle_timeout_seconds": 3601}, False, "idle timeout over an hour"),
        ("commands/begin_undo_group.json", {"name": "Turn", "idle_timeout_seconds": 1.5}, False, "fractional idle timeout"),
        ("commands/begin_undo_group.json", {"name": "Turn", "nested": True}, False, "unknown field"),
        ("commands/end_undo_group.json", {}, True, "no parameters"),
        ("commands/end_undo_group.json", {"name": "Turn"}, False, "unknown field"),
    ]
    for path, example, should_pass, label in command_cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    begun = {
        "name": "Build chair frame",
        "undo_description": "MCP: Build chair frame",
        "document_name": "chair.3dm",
        "idle_timeout_seconds": 120,
        "message": "Undo group 'Build chair frame' is open.",
    }
    ended = {
        "ended": True,
        "name": "Build chair frame",
        "end_reason": "requested",
        "command_count": 7,
        "duration_seconds": 42.3,
        "message": "Undo group 'Build chair frame' ended.",
    }
    auto = {"name": "Turn", "end_reason": "idle_timeout", "command_count": 2, "duration_seconds": 130.0}
    result_cases = [
        ("responses/begin_undo_group_result.json", begun, True, "open group"),
        ("responses/begin_undo_group_result.json", {**begun, "document_name": None}, True, "unsaved document"),
        ("responses/begin_undo_group_result.json",
         {k: v for k, v in begun.items() if k != "undo_description"}, False, "missing undo_description"),
        ("responses/begin_undo_group_result.json", {**begun, "idle_timeout_seconds": 0}, False, "zero idle timeout"),
        ("responses/end_undo_group_result.json", ended, True, "ended on request"),
        ("responses/end_undo_group_result.json", {"ended": False, "message": "No undo group is open."}, True, "none open"),
        ("responses/end_undo_group_result.json",
         {"ended": False, "message": "No undo group is open.", "last_group": auto}, True, "none open, last one idled out"),
        ("responses/end_undo_group_result.json",
         {k: v for k, v in ended.items() if k != "command_count"}, False, "ended without command_count"),
        ("responses/end_undo_group_result.json", {**ended, "end_reason": "idle_timeout"}, False, "ended reports an automatic reason"),
        ("responses/end_undo_group_result.json", {**ended, "last_group": auto}, False, "ended with last_group"),
        ("responses/end_undo_group_result.json",
         {"ended": False, "message": "m", "name": "Turn"}, False, "none open with a name"),
        ("responses/end_undo_group_result.json",
         {"ended": False, "message": "m", "last_group": {**auto, "end_reason": "requested"}}, False, "last_group ended on request"),
        ("responses/end_undo_group_result.json",
         {"ended": False, "message": "m", "last_group": {**auto, "end_reason": "crashed"}}, False, "unknown end reason"),
        ("responses/end_undo_group_result.json", {"ended": True, "message": "m"}, False, "ended without the group"),
    ]
    for path, example, should_pass, label in result_cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    return all_passed


def test_last_change_result_schema():
    """get_last_change_result: no params, and a result that is found or not."""
    print("\n=== Testing get_last_change_result ===")
    all_passed = True

    command = "commands/get_last_change_result.json"
    result = "responses/get_last_change_result_result.json"
    found = {
        "found": True, "command": "create_objects", "status": "success",
        "seconds_ago": 12.5, "document_name": "house.3dm",
        "result": {"success_count": 200, "_delta": {"created_count": 200}},
        "message": "Last change by this session: 'create_objects', success.",
    }
    failed = {
        **{k: v for k, v in found.items() if k != "result"},
        "status": "error",
        "error": {"message": "Object not found", "code": "not_found", "guidance": "Call get_objects."},
    }
    cases = [
        (command, {}, True, "no parameters"),
        (command, {"session": "a"}, False, "unknown field"),
        (result, found, True, "a successful change"),
        (result, {**found, "document_name": None}, True, "untitled document"),
        (result, failed, True, "a failed change"),
        (result, {**failed, "error": {"message": "Unknown"}}, True, "an uncoded error"),
        (result, {"found": False, "message": "No change result is kept for this session."}, True, "nothing kept"),
        (result, {"found": False, "message": "m", "command": "create_object"}, False, "not found with a command"),
        (result, {"found": True, "message": "m"}, False, "found without the change"),
        (result, {k: v for k, v in found.items() if k != "result"}, False, "success without a result"),
        (result, {**found, "error": {"message": "m"}}, False, "success with an error"),
        (result, {**failed, "result": {}}, False, "error with a result"),
        (result, {k: v for k, v in failed.items() if k != "error"}, False, "error without the error"),
        (result, {**found, "seconds_ago": -1}, False, "negative age"),
        (result, {**found, "status": "running"}, False, "unknown status"),
        (result, {**found, "params": {}}, False, "the original parameters"),
    ]
    for path, example, should_pass, label in cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    return all_passed


def test_save_document_copy_schemas():
    """save_document_copy: a .3dm path with optional overwrite, and the read-back result."""
    print("\n=== Testing save_document_copy ===")
    all_passed = True

    command = "commands/save_document_copy.json"
    result = "responses/save_document_copy_result.json"
    guid = "12345678-1234-1234-1234-123456789012"
    saved = {
        "path": "/Users/ada/Models/bracket.3dm",
        "overwritten": False,
        "file_size_bytes": 170345,
        "archive": {
            "units": "Millimeters", "file_version": 8, "object_count": 3,
            "counts_by_type": {"BREP": 1, "SURFACE": 1, "CURVE": 1},
        },
        "geometry_validity": {
            "valid_count": 3, "invalid_count": 0,
            "invalid_object_ids": [], "invalid_ids_truncated": False,
        },
    }
    empty = {
        **saved,
        "archive": {**saved["archive"], "object_count": 0, "counts_by_type": {}},
        "geometry_validity": {**saved["geometry_validity"], "valid_count": 0},
    }
    invalid = {
        **saved,
        "geometry_validity": {
            "valid_count": 2, "invalid_count": 1,
            "invalid_object_ids": [guid], "invalid_ids_truncated": False,
        },
    }
    cases = [
        (command, {"path": "/Users/ada/Models/bracket.3dm"}, True, "path only"),
        (command, {"path": "C:\\Models\\BRACKET.3DM", "overwrite": True}, True, "upper-case extension with overwrite"),
        (command, {}, False, "no path"),
        (command, {"overwrite": True}, False, "overwrite without a path"),
        (command, {"path": "/Users/ada/Models/bracket.obj"}, False, "not a .3dm path"),
        (command, {"path": "/Users/ada/Models/bracket.3dm.bak"}, False, ".3dm not at the end"),
        (command, {"path": "/Users/ada/Models/bracket"}, False, "no extension"),
        (command, {"path": 7}, False, "path not a string"),
        (command, {"path": "/tmp/a.3dm", "overwrite": "yes"}, False, "overwrite not a boolean"),
        (command, {"path": "/tmp/a.3dm", "selected_only": True}, False, "unknown field"),
        (result, saved, True, "a saved document"),
        (result, {**saved, "overwritten": True}, True, "a replaced file"),
        (result, empty, True, "an empty document"),
        (result, invalid, True, "an archive that reads back with invalid geometry"),
        (result, {
            **saved,
            "geometry_validity": {
                "valid_count": 0, "invalid_count": 80,
                "invalid_object_ids": [guid] * 50, "invalid_ids_truncated": True,
            },
        }, True, "a truncated invalid id list"),
        (result, {k: v for k, v in saved.items() if k != "archive"}, False, "no read-back facts"),
        (result, {k: v for k, v in saved.items() if k != "geometry_validity"}, False, "no validity"),
        (result, {k: v for k, v in saved.items() if k != "overwritten"}, False, "no overwritten flag"),
        (result, {**saved, "archive": {**saved["archive"], "object_count": -1}}, False, "negative object count"),
        (result, {**saved, "archive": {**saved["archive"], "counts_by_type": {"BREP": "1"}}}, False, "a count that is not a number"),
        (result, {
            **saved,
            "geometry_validity": {**invalid["geometry_validity"], "invalid_object_ids": [guid] * 51},
        }, False, "more than 50 invalid ids"),
        (result, {
            **saved,
            "geometry_validity": {**invalid["geometry_validity"], "invalid_object_ids": ["box"]},
        }, False, "an invalid id that is not a guid"),
        (result, {**saved, "document_path": "/x.3dm"}, False, "unknown field"),
    ]
    for path, example, should_pass, label in cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    for example in json.load(open(CONTRACTS_DIR / command))["examples"]:
        if list(Draft202012Validator(load_schema_with_refs(command)).iter_errors(example)):
            print(f"  FAIL: {command} example {example} rejected")
            all_passed = False

    return all_passed


def test_typed_geometry_schemas():
    """extrude_profile, array_linear and contour_curves: params and results."""
    print("\n=== Testing extrude_profile, array_linear, contour_curves ===")
    all_passed = True

    a = "12345678-1234-1234-1234-123456789012"
    b = "12345678-1234-1234-1234-123456789013"
    c = "12345678-1234-1234-1234-123456789014"

    extrude = "commands/extrude_profile.json"
    extruded = "responses/extrude_profile_result.json"
    profile = {"outer_curve_id": a, "direction": [0, 0, 1], "length": 2400}
    solid = {
        "id": c, "is_solid": True, "face_count": 14, "inner_loop_count": 2,
        "extrusion_vector": [0, 0, 2400], "volume": 1296000000.0,
        "message": "Extruded one closed solid with 2 through-opening(s)",
    }

    array = "commands/array_linear.json"
    arrayed = "responses/array_linear_result.json"
    stations = {"object_ids": [a, b], "step": [600, 0, 0], "count": 7}
    row = {"source_id": a, "step_index": 1, "offset": [600, 0, 0], "id": c}
    copies = {"copy_count": 1, "step": [600, 0, 0], "count": 2, "copies": [row]}

    contour = "commands/contour_curves.json"
    contoured = "responses/contour_curves_result.json"
    stack = {"object_ids": [a], "origin": [0, 0, 0], "normal": [0, 0, 1], "spacing": 500, "count": 2}
    hit = {"index": 0, "offset": 0, "curve_ids": [b], "closed_count": 1, "open_count": 0}
    miss = {"index": 1, "offset": 500, "curve_ids": [], "closed_count": 0, "open_count": 0}
    curves = {
        "normal": [0, 0, 1], "spacing": 500, "count": 2, "curve_count": 1,
        "contours": [{"source_id": a, "planes": [hit, miss]}],
    }

    def without(example, key):
        return {k: v for k, v in example.items() if k != key}

    cases = [
        (extrude, profile, True, "outer curve only"),
        (extrude, {**profile, "inner_curve_ids": [b, c], "name": "shaft"}, True, "two holes and a name"),
        (extrude, {**profile, "inner_curve_ids": []}, True, "empty hole list"),
        (extrude, {**profile, "direction": [0.3, -2, 5.5], "length": 0.01}, True, "oblique direction"),
        (extrude, without(profile, "outer_curve_id"), False, "no outer curve"),
        (extrude, without(profile, "direction"), False, "no direction"),
        (extrude, without(profile, "length"), False, "no length"),
        (extrude, {**profile, "length": 0}, False, "zero length"),
        (extrude, {**profile, "length": -5}, False, "negative length"),
        (extrude, {**profile, "direction": [0, 0]}, False, "two-number direction"),
        (extrude, {**profile, "direction": [0, 0, "up"]}, False, "direction with a string"),
        (extrude, {**profile, "outer_curve_id": "outer"}, False, "outer curve not a guid"),
        (extrude, {**profile, "inner_curve_ids": [b, b]}, False, "repeated hole"),
        (extrude, {**profile, "inner_curve_ids": ["hole"]}, False, "hole not a guid"),
        (extrude, {**profile, "cap": False}, False, "extrude_curve's cap option"),
        (extruded, solid, True, "a solid with two openings"),
        (extruded, without(solid, "message"), True, "no message"),
        (extruded, {**solid, "is_solid": False}, False, "a result that is not solid"),
        (extruded, {**solid, "volume": 0}, False, "zero volume"),
        (extruded, {**solid, "volume": -1296000000.0}, False, "negative volume"),
        (extruded, without(solid, "volume"), False, "no volume"),
        (extruded, without(solid, "extrusion_vector"), False, "no extrusion vector"),
        (extruded, {**solid, "inner_loop_count": -1}, False, "negative opening count"),
        (extruded, {**solid, "result_id": c}, False, "unknown field"),

        (array, stations, True, "two objects at seven stations"),
        (array, {"object_ids": [a], "step": [0, -2.5, 0.25], "count": 2}, True, "one copy"),
        (array, {"object_ids": [a], "step": [1, 0, 0], "count": 1001}, True, "1000 copies of one object"),
        (array, without(stations, "object_ids"), False, "no ids"),
        (array, without(stations, "step"), False, "no step"),
        (array, without(stations, "count"), False, "no count"),
        (array, {**stations, "object_ids": []}, False, "empty id list"),
        (array, {**stations, "object_ids": [a, a]}, False, "repeated id"),
        (array, {**stations, "object_ids": ["post"]}, False, "id not a guid"),
        (array, {**stations, "count": 1}, False, "count of 1"),
        (array, {**stations, "count": 2.5}, False, "fractional count"),
        (array, {**stations, "count": 1002}, False, "count past the copy limit"),
        (array, {**stations, "step": [600, 0]}, False, "two-number step"),
        (array, {**stations, "delete_sources": True}, False, "unknown field"),
        (arrayed, copies, True, "one copy"),
        (arrayed, {**copies, "message": "Made 1 copies"}, True, "with a message"),
        (arrayed, without(copies, "copies"), False, "no rows"),
        (arrayed, {**copies, "copies": []}, False, "empty rows"),
        (arrayed, {**copies, "copies": [without(row, "source_id")]}, False, "row without its source"),
        (arrayed, {**copies, "copies": [without(row, "offset")]}, False, "row without its offset"),
        (arrayed, {**copies, "copies": [{**row, "step_index": 0}]}, False, "step index 0 is the original"),
        (arrayed, {**copies, "copies": [{**row, "id": "copy"}]}, False, "copy id not a guid"),
        (arrayed, {**copies, "copies": [{**row, "layer": "Frame"}]}, False, "unknown row field"),

        (contour, stack, True, "two planes through one object"),
        (contour, {**stack, "object_ids": [a, b], "normal": [1, 1, 0], "count": 200}, True, "200 oblique planes"),
        (contour, {**stack, "count": 1}, True, "one plane"),
        (contour, without(stack, "origin"), False, "no origin"),
        (contour, without(stack, "normal"), False, "no normal"),
        (contour, without(stack, "spacing"), False, "no spacing"),
        (contour, without(stack, "count"), False, "no count"),
        (contour, {**stack, "object_ids": []}, False, "empty id list"),
        (contour, {**stack, "object_ids": [a, a]}, False, "repeated id"),
        (contour, {**stack, "spacing": 0}, False, "zero spacing"),
        (contour, {**stack, "spacing": -500}, False, "negative spacing"),
        (contour, {**stack, "count": 0}, False, "no planes"),
        (contour, {**stack, "count": 201}, False, "201 planes"),
        (contour, {**stack, "normal": [0, 1]}, False, "two-number normal"),
        (contour, {**stack, "plane": {"axis": "Z", "value": 0}}, False, "section_profile's plane form"),
        (contoured, curves, True, "a hit and a miss"),
        (contoured, {**curves, "curve_count": 0, "contours": [{"source_id": a, "planes": [miss]}]}, True, "nothing cut"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": [
            {**hit, "closed_count": 0, "open_count": 1}, miss]}]}, True, "an open cut"),
        (contoured, without(curves, "contours"), False, "no contours"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": []}]}, False, "a source with no planes listed"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": [without(miss, "curve_ids")]}]}, False, "a miss without its empty id list"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": [without(hit, "open_count")]}]}, False, "plane without open_count"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": [{**hit, "curve_ids": ["curve"]}]}]}, False, "curve id not a guid"),
        (contoured, {**curves, "contours": [{"source_id": a, "planes": [{**hit, "area": 4.0}]}]}, False, "section_profile's area on a plane"),
    ]
    for path, example, should_pass, label in cases:
        ok = not list(Draft202012Validator(load_schema_with_refs(path)).iter_errors(example))
        if ok == should_pass:
            print(f"  {'PASS' if should_pass else 'CORRECTLY REJECTED'}: {path} {label}")
        else:
            print(f"  FAIL: {path} {label} ({'rejected' if should_pass else 'accepted'})")
            all_passed = False

    for command in (extrude, array, contour):
        for example in json.load(open(CONTRACTS_DIR / command))["examples"]:
            if list(Draft202012Validator(load_schema_with_refs(command)).iter_errors(example)):
                print(f"  FAIL: {command} example {example} rejected")
                all_passed = False

    return all_passed


def main():
    """Run all tests."""
    print("RhinoMCP Schema Validation Tests")
    print("=" * 40)

    results = []
    results.append(("create_object", test_create_object_commands()))
    results.append(("modify_object", test_modify_object_commands()))
    results.append(("delete_object", test_delete_object_commands()))
    results.append(("select_objects", test_select_objects_commands()))
    results.append(("selection and listing filters", test_selection_and_listing_filter_schemas()))
    results.append(("layer commands", test_layer_commands()))
    results.append(("new commands", test_new_commands()))
    results.append(("other commands", test_other_commands()))
    results.append(("responses", test_responses()))
    results.append(("invalid rejection", test_invalid_examples()))
    results.append(("schema coverage", test_schema_coverage_against_protocol()))
    results.append(("contract sync (3 tiers)", test_contract_synchronization_across_tiers()))
    results.append(("protocol envelope", test_protocol_envelope()))
    results.append(("error response", test_error_response()))
    results.append(("get_context", test_get_context_schema()))
    results.append(("capture_viewport", test_capture_viewport_schema()))
    results.append(("camera commands", test_camera_schemas()))
    results.append(("undo group commands", test_undo_group_schemas()))
    results.append(("get_last_change_result", test_last_change_result_schema()))
    results.append(("save_document_copy", test_save_document_copy_schemas()))
    results.append(("typed geometry commands", test_typed_geometry_schemas()))
    test_sweep_planar_cap_schema()
    results.append(("sweep planar caps", True))

    print("\n" + "=" * 40)
    print("SUMMARY")
    print("=" * 40)

    all_passed = True
    for name, passed in results:
        status = "PASS" if passed else "FAIL"
        print(f"  {name}: {status}")
        if not passed:
            all_passed = False

    print()
    if all_passed:
        print("All tests passed!")
        return 0
    else:
        print("Some tests failed!")
        return 1


if __name__ == "__main__":
    sys.exit(main())
