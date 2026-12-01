"""Repository analyzer: git verification and Python AST indexing."""

from __future__ import annotations

import ast
import subprocess
from pathlib import Path

from task_factory.models import ModuleInfo, RepoSnapshot


class RepoAnalysisError(RuntimeError):
    """Raised when repository verification or analysis fails."""


def _run_git(repo_path: Path, args: list[str]) -> str:
    result = subprocess.run(
        ["git", "-C", str(repo_path), *args],
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RepoAnalysisError(
            f"git {' '.join(args)} failed in {repo_path}: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def verify_clean_git(repo_path: str | Path) -> tuple[str, str]:
    """Verify clean git state and return (40-char base_commit, tag_or_ref)."""
    path = Path(repo_path)
    if not path.exists():
        raise RepoAnalysisError(f"Repository path does not exist: {path}")

    status = _run_git(path, ["status", "--porcelain"])
    if status:
        raise RepoAnalysisError(
            f"Baseline repository {path} has uncommitted changes:\n{status}"
        )

    base_commit = _run_git(path, ["rev-parse", "HEAD"])
    if len(base_commit) != 40:
        raise RepoAnalysisError(f"Expected 40-char SHA, got: {base_commit!r}")

    desc = subprocess.run(
        ["git", "-C", str(path), "describe", "--tags", "--exact-match", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    tag_or_ref = desc.stdout.strip() if desc.returncode == 0 else base_commit[:12]
    return base_commit, tag_or_ref


def _index_python_file(file_path: Path, rel_path: str) -> ModuleInfo:
    source = file_path.read_text(encoding="utf-8")
    line_count = len(source.splitlines())
    tree = ast.parse(source, filename=rel_path)
    classes: list[str] = []
    public_functions: list[str] = []

    for node in tree.body:
        if isinstance(node, ast.ClassDef) and not node.name.startswith("_"):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not node.name.startswith("_"):
                public_functions.append(node.name)

    return ModuleInfo(
        path=rel_path,
        line_count=line_count,
        classes=classes,
        public_functions=public_functions,
    )


def analyze_repo(
    repo_path: str | Path,
    repo_name: str = "pallets/click",
    license_name: str = "BSD-3-Clause",
) -> RepoSnapshot:
    """Verify git state, AST-index src/click/, and inventory tests/."""
    path = Path(repo_path).resolve()
    base_commit, tag_or_ref = verify_clean_git(path)

    src_dir = path / "src" / "click"
    if not src_dir.exists():
        src_dir = path / "src"
    if not src_dir.exists():
        raise RepoAnalysisError(f"Could not find src/ directory under {path}")

    modules: list[ModuleInfo] = []
    for py_file in sorted(src_dir.rglob("*.py")):
        rel = py_file.relative_to(path).as_posix()
        modules.append(_index_python_file(py_file, rel))

    tests_dir = path / "tests"
    test_files: list[str] = []
    if tests_dir.exists():
        for test_file in sorted(tests_dir.rglob("test_*.py")):
            test_files.append(test_file.relative_to(path).as_posix())

    return RepoSnapshot(
        repo_name=repo_name,
        repo_path=str(path),
        base_commit=base_commit,
        tag_or_ref=tag_or_ref,
        license_name=license_name,
        modules=modules,
        test_files=test_files,
    )

