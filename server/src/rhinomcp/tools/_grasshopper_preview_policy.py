"""Typed preview policy shared by gh_build_graph and gh_mutate_graph."""

from typing import Annotated, Any, Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator

Selector = Annotated[str, Field(min_length=1)]


class PreviewAutoDisable(BaseModel):
    """Hides noisy previews in scope after the solve; targets are never hidden."""

    model_config = ConfigDict(extra="forbid")

    output_types: Optional[List[Selector]] = Field(
        default=None,
        description="Hide objects with an output of one of these types, for example ['Point'].",
    )
    max_items: Optional[int] = Field(
        default=None,
        ge=1,
        description="Hide objects with an output that holds more items than this.",
    )


class PreviewPolicy(BaseModel):
    """Which object previews to show after a Grasshopper graph edit."""

    model_config = ConfigDict(extra="forbid")

    mode: Literal["only", "exclude", "show", "hide", "all", "none"] = Field(
        description=(
            "only: hide everything in scope except targets. exclude: show "
            "everything in scope except targets. all / none: show or hide "
            "everything in scope. show / hide: change targets only."
        )
    )
    targets: Optional[List[Selector]] = Field(
        default=None,
        min_length=1,
        description="Aliases, instance GUIDs or nicknames. Required except for all and none.",
    )
    scope: Optional[
        Union[
            Literal["graph", "touched", "document"],
            Annotated[List[Selector], Field(min_length=1)],
        ]
    ] = Field(
        default=None,
        description=(
            "Default graph: the objects with this graph_id, or the ones this "
            "call touched when there are none. document is the whole definition."
        ),
    )
    graph_id: Optional[Selector] = Field(
        default=None, description="Graph for the scope, if not the call's own graph_id."
    )
    auto_disable: Optional[PreviewAutoDisable] = None

    @model_validator(mode="after")
    def _targets_match_mode(self) -> "PreviewPolicy":
        if self.mode in ("all", "none"):
            if self.targets:
                raise ValueError(f"mode '{self.mode}' takes no targets; use scope")
        elif not self.targets:
            raise ValueError(f"mode '{self.mode}' needs targets")
        return self


def normalize_preview_policy(policy: Any) -> Dict[str, Any]:
    """The validated policy as the JSON payload the plugin reads."""
    return PreviewPolicy.model_validate(policy).model_dump(exclude_none=True)
