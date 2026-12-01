"""Data models for the Coding Task Factory pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ModuleInfo:
    """AST summary of a Python module in the target repository."""

    path: str
    line_count: int
    classes: list[str] = field(default_factory=list)
    public_functions: list[str] = field(default_factory=list)


@dataclass
class RepoSnapshot:
    """Verified git and AST snapshot of the baseline repository."""

    repo_name: str
    repo_path: str
    base_commit: str
    tag_or_ref: str
    license_name: str
    modules: list[ModuleInfo] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RewrittenPromptSpec:
    """Structured output of the Prompt Rewriter Agent."""

    variation_axis: str
    slug: str
    raw_seed_prompt: str
    rewritten_prompt: str
    leakage_check_passed: bool

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class TaskSpec:
    """Complete specification for generating a single Harbor task."""

    slug: str
    title: str
    variation_axis: str
    summary: str
    instruction_md: str
    reference_patch: str
    feature_test_filename: str
    feature_test_code: str
    fail_to_pass: list[str]
    pass_to_pass: list[str]
    difficulty: str = "medium"
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskSpec":
        return cls(
            slug=data["slug"],
            title=data["title"],
            variation_axis=data["variation_axis"],
            summary=data["summary"],
            instruction_md=data["instruction_md"],
            reference_patch=data["reference_patch"],
            feature_test_filename=data["feature_test_filename"],
            feature_test_code=data["feature_test_code"],
            fail_to_pass=list(data["fail_to_pass"]),
            pass_to_pass=list(data["pass_to_pass"]),
            difficulty=data.get("difficulty", "medium"),
            tags=list(data.get("tags", [])),
        )


@dataclass
class ValidationResult:
    """Result of Harbor nop and oracle validation for one task."""

    slug: str
    nop_reward: float | None
    oracle_reward: float | None
    passed: bool
    nop_log_dir: str
    oracle_log_dir: str
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MutantOutcome:
    """Outcome of executing feature tests against a single AST mutant."""

    mutant_id: str
    file_path: str
    mutation_kind: str
    description: str
    killed: bool
    exit_code: int


@dataclass
class MutationReport:
    """Mutation testing summary for a single task."""

    slug: str
    total_mutants: int
    killed_mutants: int
    survived_mutants: int
    kill_rate: float
    outcomes: list[MutantOutcome] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

