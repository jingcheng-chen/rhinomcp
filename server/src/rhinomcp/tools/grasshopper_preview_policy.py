"""Typed Grasshopper preview policy shared by graph build and mutation tools."""

from typing import List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, model_validator


class PreviewAutoDisable(BaseModel):
    """Heuristics that hide noisy intermediate previews automatically."""

    model_config = ConfigDict(extra="forbid")

    output_types: Optional[List[str]] = Field(
        default=None,
        description=(
            "Grasshopper output type names to hide automatically, for example "
            "['Point','Curve','Mesh']. Explicit targets are never auto-hidden."
        ),
    )
    max_items: Optional[int] = Field(
        default=None,
        ge=1,
        description=(
            "Hide previews whose output currently holds more than this many items. "
            "Applied after a solution when output data is available."
        ),
    )


class PreviewPolicy(BaseModel):
    """Preview visibility policy for a Grasshopper graph edit.

    Modes:
    - all / none: show or hide every preview-capable object in scope.
    - only_targets: hide everything in scope except targets.
    - exclude: show everything in scope except targets.
    - only: legacy alias of only_targets.
    - show / hide: legacy forms that only affect targets.
    """

    model_config = ConfigDict(extra="forbid")

    mode: Literal["only", "show", "hide", "all", "none", "only_targets", "exclude"] = Field(
        description=(
            "Preview mode. Use only_targets/exclude/all/none for full control, "
            "or the legacy only/show/hide forms."
        )
    )
    targets: Optional[List[str]] = Field(
        default=None,
        description=(
            "Selectors (alias, persisted alias, instance GUID or nickname). "
            "Required for only/only_targets/exclude/show/hide."
        ),
    )
    scope: Optional[Union[str, List[str]]] = Field(
        default=None,
        description=(
            "Objects considered by all/none/only_targets/exclude: a selector "
            "list, or 'graph', 'touched' or 'document'."
        ),
    )
    graph_id: Optional[str] = Field(
        default=None,
        min_length=1,
        description="Optional graph scope override; defaults to the command's graph_id.",
    )
    auto_disable: Optional[PreviewAutoDisable] = Field(
        default=None,
        description="Optional noise-control heuristic for intermediate outputs.",
    )

    @model_validator(mode="after")
    def _validate_mode_fields(self) -> "PreviewPolicy":
        target_modes = {"only", "only_targets", "exclude", "show", "hide"}
        if self.mode in target_modes and not self.targets:
            raise ValueError(f"preview_policy.targets is required when mode is '{self.mode}'")
        if self.mode in {"all", "none"} and self.targets:
            raise ValueError(f"preview_policy.targets must be omitted when mode is '{self.mode}'")
        if self.mode in {"only_targets", "exclude", "all", "none"} and isinstance(self.scope, str):
            if self.scope.lower() not in {"graph", "touched", "document"}:
                raise ValueError("preview_policy.scope string must be 'graph', 'touched' or 'document'")
        return self


def normalize_preview_policy(policy: object) -> Optional[dict]:
    """Validate a PreviewPolicy and return the JSON-ready payload."""

    if policy is None:
        return None
    if isinstance(policy, dict):
        validated = PreviewPolicy.model_validate(policy)
    elif isinstance(policy, PreviewPolicy):
        validated = policy
    else:
        validated = PreviewPolicy.model_validate(policy)
    return validated.model_dump(exclude_none=True)
