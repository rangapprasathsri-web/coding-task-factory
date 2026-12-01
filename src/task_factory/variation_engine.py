"""5-axis behavioral variation engine and spec validator."""

from __future__ import annotations

import re
from dataclasses import dataclass

from task_factory.models import TaskSpec


@dataclass(frozen=True)
class VariationAxis:
    """Definition of one behavioral variation axis."""

    axis_id: str
    label: str
    description: str
    target_modules: tuple[str, ...]


VARIATION_AXES: tuple[VariationAxis, ...] = (
    VariationAxis(
        axis_id="parameter_validation",
        label="Parameter Validation & Constraints",
        description=(
            "Cross-parameter validation rules such as mutually exclusive or "
            "co-dependent option groups raising deterministic UsageError."
        ),
        target_modules=("src/click/core.py", "src/click/exceptions.py"),
    ),
    VariationAxis(
        axis_id="help_introspection",
        label="CLI Help & Introspection Formatting",
        description=(
            "Structured command schema export or custom grouped help sections "
            "without breaking default --help output."
        ),
        target_modules=("src/click/core.py", "src/click/formatting.py"),
    ),
    VariationAxis(
        axis_id="env_precedence",
        label="Environment & Precedence Resolution",
        description=(
            "Prefix-scoped envvar resolution or explicit parameter value-source "
            "metadata tracking across CLI, envvar, default_map, and defaults."
        ),
        target_modules=("src/click/core.py",),
    ),
    VariationAxis(
        axis_id="group_dispatch",
        label="Command Group Dispatch & Lifecycle",
        description=(
            "Command aliases or configurable typo/fuzzy subcommand suggestions "
            "during group resolution and invocation."
        ),
        target_modules=("src/click/core.py", "src/click/decorators.py"),
    ),
    VariationAxis(
        axis_id="completion_ergonomics",
        label="Shell Completion & Output Ergonomics",
        description=(
            "Deprecated option warning emission or deterministic completion "
            "candidate filtering/ranking."
        ),
        target_modules=("src/click/core.py", "src/click/shell_completion.py"),
    ),
)

VALID_AXIS_IDS = {axis.axis_id for axis in VARIATION_AXES}

BUGFIX_KEYWORDS = (
    "fix bug",
    "bugfix",
    "bug fix",
    "regression",
    "hotfix",
    "crash fix",
    "patch vulnerability",
    "cve-",
    "exploit",
)


class SpecValidationError(ValueError):
    """Raised when generated task specs violate diversity or quality rules."""


def get_axis(axis_id: str) -> VariationAxis:
    for axis in VARIATION_AXES:
        if axis.axis_id == axis_id:
            return axis
    raise SpecValidationError(f"Unknown variation axis: {axis_id!r}")


def validate_task_specs(
    specs: list[TaskSpec],
    require_all_axes: bool = True,
) -> None:
    """Programmatically validate uniqueness, axis diversity, and non-bugfix rules."""
    if not specs:
        raise SpecValidationError("Task spec list cannot be empty.")

    seen_slugs: set[str] = set()
    seen_titles: set[str] = set()
    seen_axes: set[str] = set()

    for spec in specs:
        if not re.fullmatch(r"[a-z0-9][a-z0-9\-]{2,60}", spec.slug):
            raise SpecValidationError(
                f"Invalid slug {spec.slug!r}: must be lowercase alphanumeric/hyphen."
            )
        if spec.slug in seen_slugs:
            raise SpecValidationError(f"Duplicate task slug: {spec.slug!r}")
        seen_slugs.add(spec.slug)

        norm_title = spec.title.strip().lower()
        if not norm_title:
            raise SpecValidationError(f"Empty title for slug {spec.slug!r}")
        if norm_title in seen_titles:
            raise SpecValidationError(f"Duplicate task title: {spec.title!r}")
        seen_titles.add(norm_title)

        if spec.variation_axis not in VALID_AXIS_IDS:
            raise SpecValidationError(
                f"Invalid variation_axis {spec.variation_axis!r} for {spec.slug!r}. "
                f"Must be one of {sorted(VALID_AXIS_IDS)}"
            )
        if spec.variation_axis in seen_axes:
            raise SpecValidationError(
                f"Duplicate variation_axis {spec.variation_axis!r}; "
                "each task must cover a distinct behavioral axis."
            )
        seen_axes.add(spec.variation_axis)

        combined_text = " ".join(
            [spec.slug, spec.title, spec.summary, spec.instruction_md]
        ).lower()
        for kw in BUGFIX_KEYWORDS:
            if kw in combined_text:
                raise SpecValidationError(
                    f"Task {spec.slug!r} contains disallowed bug-fix/exploit keyword {kw!r}."
                )

        if not spec.instruction_md.strip():
            raise SpecValidationError(f"Task {spec.slug!r} has empty instruction_md.")
        if not spec.reference_patch.strip():
            raise SpecValidationError(f"Task {spec.slug!r} has empty reference_patch.")
        if not spec.feature_test_code.strip():
            raise SpecValidationError(f"Task {spec.slug!r} has empty feature_test_code.")
        if not spec.fail_to_pass:
            raise SpecValidationError(f"Task {spec.slug!r} has empty fail_to_pass list.")
        if not spec.pass_to_pass:
            raise SpecValidationError(f"Task {spec.slug!r} has empty pass_to_pass list.")
        if "diff --git" in spec.instruction_md or "@@" in spec.instruction_md:
            raise SpecValidationError(
                f"Task {spec.slug!r} instruction_md appears to leak patch diff markers."
            )

    if require_all_axes and seen_axes != VALID_AXIS_IDS:
        missing = sorted(VALID_AXIS_IDS - seen_axes)
        raise SpecValidationError(
            f"All 5 variation axes must be covered; missing: {missing}"
        )
