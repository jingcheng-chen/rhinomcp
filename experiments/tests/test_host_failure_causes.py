import pytest
from experiments.workflow.flaws import cause


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (
            "Execution tools are refused during supervised host trials until M5 isolation is verified; attempt recorded",
            "host_execution_refusal",
        ),
        (
            "Component outside reviewed stock math/geometry catalog; script, file and external plugin components refused on host",
            "host_component_refusal",
        ),
        ("Tool outside pilot scope", "gateway_scope"),
        ("Task tool-call budget exhausted", "gateway_scope"),
        ("Tool outside reviewed Grasshopper scope", "gateway_scope"),
        ("GH object budget exceeded", "gateway_scope"),
        ("GH collection budget exceeded", "gateway_scope"),
        ("GH argument nesting budget exceeded", "gateway_scope"),
        ("GH text budget exceeded", "gateway_scope"),
        ("Finite bounded GH inputs required", "gateway_scope"),
        ("GH document creation must keep the owned canvas active", "gateway_scope"),
        ("Every Grasshopper attempt must start with gh_create_document", "gateway_scope"),
        (
            "Grasshopper is outside this Rhino document task; its catalog is visible but its documents are not owned",
            "gateway_scope",
        ),
        ("Active Rhino document changed; refusing this operation", "gateway_scope"),
        (
            "Owned empty Rhino or active Grasshopper document changed; refusing operation",
            "gateway_scope",
        ),
        (
            "Error executing tool update_object_attributes: Communication error with Rhino: Layer 'Joined' not found.",
            "missing_layer",
        ),
        (
            "Communication error with Rhino: Object lookup requires 'id' or 'name'.",
            "schema_input",
        ),
        ("Object 'missing' not found.", "missing_object"),
    ],
)
def test_host_rejections_and_layer_errors_are_not_plugin_object_failures(
    message, expected
):
    assert (
        cause({"result": {"content": [{"type": "text", "text": message}]}}) == expected
    )
