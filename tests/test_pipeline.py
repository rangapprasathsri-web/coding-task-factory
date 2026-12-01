"""Unit tests for the Coding Task Factory pipeline."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from task_factory.harbor_builder import build_harbor_task, validate_harbor_structure
from task_factory.llm_client import MockProvider, SpecDirectoryProvider, detect_provider
from task_factory.models import RepoSnapshot, TaskSpec
from task_factory.mutation_tester import _generate_mutants, _parse_changed_lines
from task_factory.prompt_rewriter import check_prompt_leakage, rewrite_all_axes
from task_factory.repo_analyzer import analyze_repo, verify_clean_git
from task_factory.validator import _parse_reward
from task_factory.variation_engine import (
    VARIATION_AXES,
    SpecValidationError,
    validate_task_specs,
)


def test_detect_provider_priority(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert detect_provider() == "spec"

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    assert detect_provider() == "openai"

    monkeypatch.setenv("GEMINI_API_KEY", "gem-test")
    assert detect_provider() == "gemini"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-test")
    assert detect_provider() == "anthropic"


def test_repo_analyzer_on_baseline() -> None:
    baseline = Path(__file__).resolve().parent.parent / "baselines" / "click"
    if not baseline.exists():
        pytest.skip("baselines/click not cloned")
    sha, tag = verify_clean_git(baseline)
    assert len(sha) == 40
    assert tag
    snap = analyze_repo(baseline)
    assert snap.base_commit == sha
    assert any(m.path.endswith("core.py") for m in snap.modules)
    assert len(snap.test_files) >= 5


def test_mock_provider_and_variation_validation() -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="a" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py", "tests/test_options.py"],
    )
    specs = MockProvider().synthesize_all(snap, {})
    assert len(specs) == len(VARIATION_AXES)
    validate_task_specs(specs, require_all_axes=True)


def test_variation_engine_rejects_bugfix_and_duplicates() -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="a" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py"],
    )
    specs = MockProvider().synthesize_all(snap, {})
    specs[0].title = "Fix bug in parameter parsing"
    with pytest.raises(SpecValidationError, match="bug-fix"):
        validate_task_specs(specs)

    specs = MockProvider().synthesize_all(snap, {})
    specs[1].variation_axis = specs[0].variation_axis
    with pytest.raises(SpecValidationError, match="Duplicate variation_axis"):
        validate_task_specs(specs)


def test_variation_engine_rejects_patch_leak() -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="a" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py"],
    )
    specs = MockProvider().synthesize_all(snap, {})
    specs[0].instruction_md += "\ndiff --git a/x b/x\n"
    with pytest.raises(SpecValidationError, match="leak"):
        validate_task_specs(specs)


def test_harbor_builder_and_structure_check(tmp_path: Path) -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="b" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py"],
    )
    spec = MockProvider().synthesize_all(snap, {})[0]
    task_dir = build_harbor_task(spec, base_commit=snap.base_commit, out_dir=tmp_path)
    errors = validate_harbor_structure(task_dir)
    assert errors == []


def test_spec_directory_provider(tmp_path: Path) -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="c" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py"],
    )
    spec = MockProvider().synthesize_all(snap, {})[0]
    (tmp_path / f"{spec.slug}.json").write_text(json.dumps(spec.to_dict()), encoding="utf-8")
    loaded = SpecDirectoryProvider(tmp_path).synthesize_all(snap, {})
    assert len(loaded) == 1
    assert loaded[0].slug == spec.slug


def test_mutation_ast_generation() -> None:
    patch = (
        "diff --git a/src/click/demo.py b/src/click/demo.py\n"
        "--- a/src/click/demo.py\n"
        "+++ b/src/click/demo.py\n"
        "@@ -1,1 +1,6 @@\n"
        "+def check(x):\n"
        "+    if x < 0:\n"
        "+        raise ValueError('neg')\n"
        "+    return True\n"
    )
    changed = _parse_changed_lines(patch)
    assert "src/click/demo.py" in changed
    src = "def check(x):\n    if x < 0:\n        raise ValueError('neg')\n    return True\n"
    mutants = _generate_mutants("src/click/demo.py", src, changed["src/click/demo.py"], max_mutants=5)
    assert len(mutants) >= 3


def test_parse_reward(tmp_path: Path) -> None:
    vdir = tmp_path / "trial" / "verifier"
    vdir.mkdir(parents=True)
    (vdir / "reward.txt").write_text("1.0\n", encoding="utf-8")
    assert _parse_reward(tmp_path) == 1.0

    (vdir / "reward.txt").unlink()
    (tmp_path / "trial" / "result.json").write_text(
        json.dumps({"verifier_result": {"rewards": {"reward": 0.0}}}),
        encoding="utf-8",
    )
    assert _parse_reward(tmp_path) == 0.0


def test_prompt_rewriter_leakage_guard() -> None:
    assert check_prompt_leakage("Add Option.mutually_exclusive raising UsageError.") is True
    assert check_prompt_leakage("See diff --git a/src/click/core.py") is False
    assert check_prompt_leakage("Hunk @@ -10,2 +10,3 @@") is False
    assert check_prompt_leakage("Edit around line 42 in core.py") is False
    assert check_prompt_leakage("Check src/click/core.py:1090") is False


def test_prompt_rewriter_all_axes(tmp_path: Path) -> None:
    snap = RepoSnapshot(
        repo_name="pallets/click",
        repo_path="/tmp/click",
        base_commit="d" * 40,
        tag_or_ref="8.5.1",
        license_name="BSD-3-Clause",
        test_files=["tests/test_basic.py"],
    )
    out_json = tmp_path / "prompt_rewrites.json"
    rewrites = rewrite_all_axes(snap, provider="spec", log_path=out_json)
    assert len(rewrites) == 5
    assert all(r.leakage_check_passed for r in rewrites)
    data = json.loads(out_json.read_text(encoding="utf-8"))
    assert data["all_leakage_checks_passed"] is True
    assert data["total_rewrites"] == 5


