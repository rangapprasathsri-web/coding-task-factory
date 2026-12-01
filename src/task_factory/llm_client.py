"""Pluggable synthesis providers (anthropic, gemini, openai, spec, mock) and self-repair loop."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from task_factory.models import RepoSnapshot, RewrittenPromptSpec, TaskSpec
from task_factory.prompt_rewriter import rewrite_prompt
from task_factory.variation_engine import VARIATION_AXES, VariationAxis


class SynthesisError(RuntimeError):
    """Raised when spec synthesis or patch verification fails."""


def detect_provider() -> str:
    """Auto-detect available LLM API key in priority order, else fall back to 'spec'."""
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("GEMINI_API_KEY"):
        return "gemini"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    return "spec"


def _build_prompt(
    axis: VariationAxis,
    snapshot: RepoSnapshot,
    excerpts: str,
    rewritten: RewrittenPromptSpec | None = None,
) -> str:
    rewritten_spec = rewritten or rewrite_prompt(axis, snapshot, provider="spec")
    modules_summary = "\n".join(
        f"- {m.path} ({m.line_count} lines): classes={m.classes[:8]}, funcs={m.public_functions[:8]}"
        for m in snapshot.modules[:20]
    )
    tests_summary = "\n".join(f"- {t}" for t in snapshot.test_files[:25])
    return (
        f"You are designing a feature-development coding benchmark task for {snapshot.repo_name} "
        f"at base commit {snapshot.base_commit} ({snapshot.tag_or_ref}).\n\n"
        f"Variation Axis: {axis.axis_id} ({axis.label})\n"
        f"Target Slug: {rewritten_spec.slug}\n\n"
        f"Rewritten Engineering Specification (MUST follow strictly):\n"
        f"{rewritten_spec.rewritten_prompt}\n\n"
        f"Repository Modules:\n{modules_summary}\n\n"
        f"Available Regression Test Files:\n{tests_summary}\n\n"
        f"Relevant Source Excerpts:\n{excerpts}\n\n"
        "Return a single JSON object with keys: slug, title, variation_axis, summary, "
        "instruction_md, reference_patch, feature_test_filename, feature_test_code, "
        "fail_to_pass, pass_to_pass, difficulty, tags.\n"
        "Rules: Feature development ONLY (no bug fixes), must not exist upstream, "
        "instruction_md must NOT leak the patch, reference_patch must be valid `git apply` unified diff."
    )


def _extract_json(text: str) -> dict[str, Any]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        if lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        cleaned = "\n".join(lines).strip()
    return json.loads(cleaned)


class BaseProvider:
    """Base interface for task-spec synthesis providers."""

    name: str = "base"

    def synthesize_all(
        self,
        snapshot: RepoSnapshot,
        excerpts_by_axis: dict[str, str],
    ) -> list[TaskSpec]:
        raise NotImplementedError

    def repair_spec(
        self,
        spec: TaskSpec,
        error_log: str,
        snapshot: RepoSnapshot,
    ) -> TaskSpec | None:
        return None


class AnthropicProvider(BaseProvider):
    name = "anthropic"

    def __init__(self, model: str = "claude-sonnet-4-20250514") -> None:
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model

    def _call(self, prompt: str) -> str:
        msg = self.client.messages.create(
            model=self.model,
            max_tokens=8192,
            messages=[{"role": "user", "content": prompt}],
        )
        return "".join(
            block.text for block in msg.content if getattr(block, "type", "") == "text"
        )

    def synthesize_all(
        self, snapshot: RepoSnapshot, excerpts_by_axis: dict[str, str]
    ) -> list[TaskSpec]:
        specs: list[TaskSpec] = []
        for axis in VARIATION_AXES:
            prompt = _build_prompt(axis, snapshot, excerpts_by_axis.get(axis.axis_id, ""))
            data = _extract_json(self._call(prompt))
            specs.append(TaskSpec.from_dict(data))
        return specs

    def repair_spec(
        self, spec: TaskSpec, error_log: str, snapshot: RepoSnapshot
    ) -> TaskSpec | None:
        prompt = (
            f"The previous task spec for {spec.slug!r} failed local patch/pytest verification.\n"
            f"Error output:\n{error_log[-4000:]}\n\n"
            f"Previous JSON:\n{json.dumps(spec.to_dict(), indent=2)}\n\n"
            "Fix reference_patch and/or feature_test_code and return the full corrected JSON."
        )
        data = _extract_json(self._call(prompt))
        return TaskSpec.from_dict(data)


class GeminiProvider(BaseProvider):
    name = "gemini"

    def __init__(self, model: str = "gemini-2.5-pro") -> None:
        from google import genai

        self.client = genai.Client()
        self.model = model

    def _call(self, prompt: str) -> str:
        resp = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
        )
        return resp.text or ""

    def synthesize_all(
        self, snapshot: RepoSnapshot, excerpts_by_axis: dict[str, str]
    ) -> list[TaskSpec]:
        specs: list[TaskSpec] = []
        for axis in VARIATION_AXES:
            prompt = _build_prompt(axis, snapshot, excerpts_by_axis.get(axis.axis_id, ""))
            data = _extract_json(self._call(prompt))
            specs.append(TaskSpec.from_dict(data))
        return specs

    def repair_spec(
        self, spec: TaskSpec, error_log: str, snapshot: RepoSnapshot
    ) -> TaskSpec | None:
        prompt = (
            f"Fix the failing task spec {spec.slug!r}.\nError:\n{error_log[-4000:]}\n\n"
            f"JSON:\n{json.dumps(spec.to_dict(), indent=2)}"
        )
        data = _extract_json(self._call(prompt))
        return TaskSpec.from_dict(data)


class OpenAIProvider(BaseProvider):
    name = "openai"

    def __init__(self, model: str = "gpt-4.1") -> None:
        import openai

        self.client = openai.OpenAI()
        self.model = model

    def _call(self, prompt: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "user", "content": prompt}],
            response_format={"type": "json_object"},
        )
        return resp.choices[0].message.content or "{}"

    def synthesize_all(
        self, snapshot: RepoSnapshot, excerpts_by_axis: dict[str, str]
    ) -> list[TaskSpec]:
        specs: list[TaskSpec] = []
        for axis in VARIATION_AXES:
            prompt = _build_prompt(axis, snapshot, excerpts_by_axis.get(axis.axis_id, ""))
            data = _extract_json(self._call(prompt))
            specs.append(TaskSpec.from_dict(data))
        return specs

    def repair_spec(
        self, spec: TaskSpec, error_log: str, snapshot: RepoSnapshot
    ) -> TaskSpec | None:
        prompt = (
            f"Fix the failing task spec {spec.slug!r}.\nError:\n{error_log[-4000:]}\n\n"
            f"JSON:\n{json.dumps(spec.to_dict(), indent=2)}"
        )
        data = _extract_json(self._call(prompt))
        return TaskSpec.from_dict(data)


class SpecDirectoryProvider(BaseProvider):
    """Loads pre-synthesized structured task-spec JSONs from --spec-dir."""

    name = "spec"

    def __init__(self, spec_dir: str | Path) -> None:
        self.spec_dir = Path(spec_dir)

    def synthesize_all(
        self, snapshot: RepoSnapshot, excerpts_by_axis: dict[str, str]
    ) -> list[TaskSpec]:
        if not self.spec_dir.exists():
            raise SynthesisError(f"Spec directory does not exist: {self.spec_dir}")
        json_files = sorted(self.spec_dir.glob("*.json"))
        if not json_files:
            raise SynthesisError(f"No .json task specs found in {self.spec_dir}")
        specs: list[TaskSpec] = []
        for jf in json_files:
            data = json.loads(jf.read_text(encoding="utf-8"))
            specs.append(TaskSpec.from_dict(data))
        return specs


class MockProvider(BaseProvider):
    """Deterministic offline mock provider for unit tests."""

    name = "mock"

    def synthesize_all(
        self, snapshot: RepoSnapshot, excerpts_by_axis: dict[str, str]
    ) -> list[TaskSpec]:
        specs: list[TaskSpec] = []
        for idx, axis in enumerate(VARIATION_AXES, start=1):
            slug = f"mock-{axis.axis_id.replace('_', '-')}"
            test_file = f"tests/test_feature_{slug.replace('-', '_')}.py"
            specs.append(
                TaskSpec(
                    slug=slug,
                    title=f"Mock Feature {idx}: {axis.label}",
                    variation_axis=axis.axis_id,
                    summary=f"Add new capability for {axis.label}.",
                    instruction_md=(
                        f"# {axis.label}\n\n"
                        f"Implement a new feature in Click for `{axis.axis_id}`.\n"
                    ),
                    reference_patch=(
                        "diff --git a/src/click/__init__.py b/src/click/__init__.py\n"
                        "--- a/src/click/__init__.py\n"
                        "+++ b/src/click/__init__.py\n"
                        "@@ -1,1 +1,2 @@\n"
                        " from .core import Argument as Argument\n"
                        f"+# mock feature {idx}\n"
                    ),
                    feature_test_filename=test_file,
                    feature_test_code=(
                        "def test_mock_feature():\n"
                        "    assert True\n"
                    ),
                    fail_to_pass=[f"{test_file}::test_mock_feature"],
                    pass_to_pass=snapshot.test_files[:2] or ["tests/test_basic.py"],
                )
            )
        return specs


def get_provider(name: str, spec_dir: str | Path = "specs") -> BaseProvider:
    if name == "auto":
        name = detect_provider()
    if name == "anthropic":
        return AnthropicProvider()
    if name == "gemini":
        return GeminiProvider()
    if name == "openai":
        return OpenAIProvider()
    if name == "spec":
        return SpecDirectoryProvider(spec_dir)
    if name == "mock":
        return MockProvider()
    raise SynthesisError(f"Unknown provider: {name!r}")


def collect_source_excerpts(repo_path: str | Path, max_lines: int = 120) -> dict[str, str]:
    """Read short source excerpts per variation axis for LLM context."""
    root = Path(repo_path)
    excerpts: dict[str, str] = {}
    for axis in VARIATION_AXES:
        parts: list[str] = []
        for rel in axis.target_modules:
            p = root / rel
            if p.exists():
                lines = p.read_text(encoding="utf-8").splitlines()[:max_lines]
                parts.append(f"### {rel}\n" + "\n".join(lines))
        excerpts[axis.axis_id] = "\n\n".join(parts)
    return excerpts


def _run_pytest(workdir: Path, targets: list[str]) -> tuple[int, str]:
    env = os.environ.copy()
    env["PYTHONPATH"] = str(workdir / "src")
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", *targets],
        cwd=str(workdir),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + "\n" + proc.stderr


def verify_and_repair_spec(
    spec: TaskSpec,
    repo_path: str | Path,
    provider: BaseProvider | None = None,
    snapshot: RepoSnapshot | None = None,
    max_repairs: int = 3,
) -> TaskSpec:
    """Verify baseline fails, patch applies cleanly, and feature + regression tests pass."""
    src_repo = Path(repo_path).resolve()
    current = spec

    for attempt in range(max_repairs + 1):
        with tempfile.TemporaryDirectory(prefix=f"verify-{current.slug}-") as tmp:
            work = Path(tmp) / "repo"
            shutil.copytree(src_repo, work)

            test_rel = Path(current.feature_test_filename)
            test_dst = work / test_rel
            test_dst.parent.mkdir(parents=True, exist_ok=True)

            # 1. Verify feature tests fail on unmodified baseline
            test_dst.write_text(current.feature_test_code, encoding="utf-8")
            base_rc, base_out = _run_pytest(work, current.fail_to_pass)
            if base_rc == 0:
                err = (
                    f"Baseline check failed for {current.slug}: "
                    f"fail_to_pass tests unexpectedly passed without patch!\n{base_out}"
                )
                if provider and snapshot and attempt < max_repairs:
                    repaired = provider.repair_spec(current, err, snapshot)
                    if repaired is not None:
                        current = repaired
                        continue
                raise SynthesisError(err)

            test_dst.unlink()

            # 2. Apply reference.patch
            patch_file = Path(tmp) / "reference.patch"
            patch_file.write_text(current.reference_patch, encoding="utf-8")
            apply_proc = subprocess.run(
                ["git", "-C", str(work), "apply", str(patch_file)],
                capture_output=True,
                text=True,
                check=False,
            )
            if apply_proc.returncode != 0:
                err = f"git apply failed for {current.slug}:\n{apply_proc.stderr}"
                if provider and snapshot and attempt < max_repairs:
                    repaired = provider.repair_spec(current, err, snapshot)
                    if repaired is not None:
                        current = repaired
                        continue
                raise SynthesisError(err)

            # 3. Run fail_to_pass and pass_to_pass with patch applied
            test_dst.write_text(current.feature_test_code, encoding="utf-8")
            f2p_rc, f2p_out = _run_pytest(work, current.fail_to_pass)
            if f2p_rc != 0:
                err = f"fail_to_pass failed after patch for {current.slug}:\n{f2p_out}"
                if provider and snapshot and attempt < max_repairs:
                    repaired = provider.repair_spec(current, err, snapshot)
                    if repaired is not None:
                        current = repaired
                        continue
                raise SynthesisError(err)

            p2p_rc, p2p_out = _run_pytest(work, current.pass_to_pass)
            if p2p_rc != 0:
                err = f"pass_to_pass regression failed for {current.slug}:\n{p2p_out}"
                if provider and snapshot and attempt < max_repairs:
                    repaired = provider.repair_spec(current, err, snapshot)
                    if repaired is not None:
                        current = repaired
                        continue
                raise SynthesisError(err)

            return current

    raise SynthesisError(f"Exhausted {max_repairs} repair attempts for {current.slug}")

