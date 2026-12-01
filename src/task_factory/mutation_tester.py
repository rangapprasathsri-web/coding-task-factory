"""AST mutation tester to verify feature test suites detect broken code."""

from __future__ import annotations

import ast
import copy
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from task_factory.models import MutantOutcome, MutationReport


def _parse_changed_lines(patch_text: str) -> dict[str, set[int]]:
    """Extract added/modified line numbers per src/*.py file from a unified diff."""
    changed: dict[str, set[int]] = {}
    current_file: str | None = None
    new_line = 0

    for line in patch_text.splitlines():
        if line.startswith("+++ b/"):
            candidate = line[6:].strip()
            if candidate.startswith("src/") and candidate.endswith(".py"):
                current_file = candidate
                changed.setdefault(current_file, set())
            else:
                current_file = None
        elif line.startswith("@@ ") and current_file is not None:
            m = re.search(r"\+(\d+)(?:,\d+)?", line)
            if m:
                new_line = int(m.group(1))
        elif current_file is not None:
            if line.startswith("+") and not line.startswith("+++"):
                changed[current_file].add(new_line)
                new_line += 1
            elif line.startswith("-") and not line.startswith("---"):
                continue
            else:
                new_line += 1
    return changed


def _generate_mutants(
    rel_path: str,
    source: str,
    target_lines: set[int],
    max_mutants: int = 5,
) -> list[tuple[str, str, str]]:
    """Generate (mutation_kind, description, mutated_source) tuples via Python AST."""
    tree = ast.parse(source, filename=rel_path)
    mutants: list[tuple[str, str, str]] = []

    class CandidateFinder(ast.NodeVisitor):
        def __init__(self) -> None:
            self.candidates: list[tuple[int, str, str]] = []

        def _in_scope(self, node: ast.AST) -> bool:
            lineno = getattr(node, "lineno", None)
            if lineno is None:
                return False
            if not target_lines:
                return True
            return lineno in target_lines

        def visit_If(self, node: ast.If) -> None:
            if self._in_scope(node):
                self.candidates.append(
                    (node.lineno, "negate_if", f"Negate `if` condition at line {node.lineno}")
                )
            self.generic_visit(node)

        def visit_Raise(self, node: ast.Raise) -> None:
            if self._in_scope(node):
                self.candidates.append(
                    (node.lineno, "drop_raise", f"Drop `raise` statement at line {node.lineno}")
                )
            self.generic_visit(node)

        def visit_Return(self, node: ast.Return) -> None:
            if self._in_scope(node) and node.value is not None:
                if not (isinstance(node.value, ast.Constant) and node.value.value is None):
                    self.candidates.append(
                        (node.lineno, "return_none", f"Replace `return` with `return None` at line {node.lineno}")
                    )
            self.generic_visit(node)

        def visit_Constant(self, node: ast.Constant) -> None:
            if self._in_scope(node) and isinstance(node.value, bool):
                self.candidates.append(
                    (node.lineno, "flip_bool", f"Flip boolean `{node.value}` at line {node.lineno}")
                )
            self.generic_visit(node)

        def visit_UnaryOp(self, node: ast.UnaryOp) -> None:
            if self._in_scope(node) and isinstance(node.op, ast.USub):
                self.candidates.append(
                    (node.lineno, "drop_usub", f"Invert unary minus at line {node.lineno}")
                )
            self.generic_visit(node)

        def visit_Compare(self, node: ast.Compare) -> None:
            if self._in_scope(node) and node.ops and isinstance(
                node.ops[0], (ast.Eq, ast.NotEq, ast.In, ast.NotIn, ast.Is, ast.IsNot)
            ):
                self.candidates.append(
                    (node.lineno, "invert_cmp", f"Invert comparison at line {node.lineno}")
                )
            self.generic_visit(node)

    finder = CandidateFinder()
    finder.visit(tree)

    seen_keys: set[tuple[int, str]] = set()
    for lineno, kind, desc in finder.candidates:
        if (lineno, kind) in seen_keys:
            continue
        seen_keys.add((lineno, kind))

        mutated_tree = copy.deepcopy(tree)
        applied = False

        class SingleMutator(ast.NodeTransformer):
            def visit_If(self, node: ast.If) -> ast.AST:
                nonlocal applied
                if not applied and kind == "negate_if" and node.lineno == lineno:
                    applied = True
                    node.test = ast.UnaryOp(op=ast.Not(), operand=node.test)
                    return node
                return self.generic_visit(node)

            def visit_Raise(self, node: ast.Raise) -> ast.AST:
                nonlocal applied
                if not applied and kind == "drop_raise" and node.lineno == lineno:
                    applied = True
                    return ast.Pass()
                return self.generic_visit(node)

            def visit_Return(self, node: ast.Return) -> ast.AST:
                nonlocal applied
                if not applied and kind == "return_none" and node.lineno == lineno:
                    applied = True
                    node.value = ast.Constant(value=None)
                    return node
                return self.generic_visit(node)

            def visit_Constant(self, node: ast.Constant) -> ast.AST:
                nonlocal applied
                if not applied and kind == "flip_bool" and node.lineno == lineno and isinstance(node.value, bool):
                    applied = True
                    node.value = not node.value
                    return node
                return node

            def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.AST:
                nonlocal applied
                if not applied and kind == "drop_usub" and node.lineno == lineno and isinstance(node.op, ast.USub):
                    applied = True
                    node.op = ast.UAdd()
                    return node
                return self.generic_visit(node)

            def visit_Compare(self, node: ast.Compare) -> ast.AST:
                nonlocal applied
                if not applied and kind == "invert_cmp" and node.lineno == lineno and node.ops:
                    op_map = {
                        ast.Eq: ast.NotEq(),
                        ast.NotEq: ast.Eq(),
                        ast.In: ast.NotIn(),
                        ast.NotIn: ast.In(),
                        ast.Is: ast.IsNot(),
                        ast.IsNot: ast.Is(),
                    }
                    replacement = op_map.get(type(node.ops[0]))
                    if replacement is not None:
                        applied = True
                        node.ops[0] = replacement
                        return node
                return self.generic_visit(node)

        mutated_tree = SingleMutator().visit(mutated_tree)
        ast.fix_missing_locations(mutated_tree)
        if applied:
            mutants.append((kind, desc, ast.unparse(mutated_tree) + "\n"))
        if len(mutants) >= max_mutants:
            break

    return mutants


def run_mutation_for_task(
    task_dir: Path,
    baseline_repo: Path,
    max_mutants_per_task: int = 5,
) -> MutationReport:
    """Apply reference.patch in temp copy, inject AST mutants, and run feature tests."""
    slug = task_dir.name
    patch_text = (task_dir / "solution" / "reference.patch").read_text(encoding="utf-8")
    fail_to_pass = json.loads((task_dir / "tests" / "fail_to_pass.json").read_text(encoding="utf-8"))
    test_files = list((task_dir / "tests").glob("test_feature_*.py"))
    if not test_files:
        raise FileNotFoundError(f"No test_feature_*.py found in {task_dir / 'tests'}")
    test_file = test_files[0]

    changed_lines = _parse_changed_lines(patch_text)

    with tempfile.TemporaryDirectory(prefix=f"mutate-{slug}-") as tmp:
        work = Path(tmp) / "repo"
        shutil.copytree(baseline_repo, work)

        patch_path = Path(tmp) / "reference.patch"
        patch_path.write_text(patch_text, encoding="utf-8")
        subprocess.run(
            ["git", "-C", str(work), "apply", str(patch_path)],
            check=True,
            capture_output=True,
            text=True,
        )

        # Copy feature test into temp repo
        rel_test = Path("tests") / test_file.name
        (work / rel_test).write_text(test_file.read_text(encoding="utf-8"), encoding="utf-8")

        all_mutants: list[tuple[str, str, str, str]] = []
        for rel_py, lines in changed_lines.items():
            py_path = work / rel_py
            if not py_path.exists():
                continue
            orig_source = py_path.read_text(encoding="utf-8")
            for kind, desc, mut_src in _generate_mutants(
                rel_py, orig_source, lines, max_mutants=max_mutants_per_task
            ):
                all_mutants.append((rel_py, kind, desc, mut_src))
            if len(all_mutants) >= max_mutants_per_task:
                break

        all_mutants = all_mutants[:max_mutants_per_task]
        outcomes: list[MutantOutcome] = []
        env = os.environ.copy()
        env["PYTHONPATH"] = str(work / "src")

        for idx, (rel_py, kind, desc, mut_src) in enumerate(all_mutants, start=1):
            py_path = work / rel_py
            orig_source = py_path.read_text(encoding="utf-8")
            try:
                py_path.write_text(mut_src, encoding="utf-8")
                proc = subprocess.run(
                    [sys.executable, "-m", "pytest", "-q", *fail_to_pass],
                    cwd=str(work),
                    env=env,
                    capture_output=True,
                    text=True,
                    check=False,
                )
                killed = proc.returncode != 0
                outcomes.append(
                    MutantOutcome(
                        mutant_id=f"{slug}-m{idx}",
                        file_path=rel_py,
                        mutation_kind=kind,
                        description=desc,
                        killed=killed,
                        exit_code=proc.returncode,
                    )
                )
            finally:
                py_path.write_text(orig_source, encoding="utf-8")

    total = len(outcomes)
    killed_count = sum(1 for o in outcomes if o.killed)
    survived_count = total - killed_count
    kill_rate = round(killed_count / total, 4) if total > 0 else 0.0

    return MutationReport(
        slug=slug,
        total_mutants=total,
        killed_mutants=killed_count,
        survived_mutants=survived_count,
        kill_rate=kill_rate,
        outcomes=outcomes,
    )


def mutate_all_tasks(
    tasks_dir: str | Path,
    baseline_repo: str | Path,
    report_path: str | Path,
) -> list[MutationReport]:
    """Run AST mutation testing across all tasks in tasks_dir."""
    tasks_root = Path(tasks_dir)
    repo = Path(baseline_repo).resolve()
    out_file = Path(report_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    reports: list[MutationReport] = []
    for td in sorted(p for p in tasks_root.iterdir() if p.is_dir()):
        reports.append(run_mutation_for_task(td, repo))

    total_m = sum(r.total_mutants for r in reports)
    killed_m = sum(r.killed_mutants for r in reports)
    overall_rate = round(killed_m / total_m, 4) if total_m > 0 else 0.0

    payload = {
        "total_tasks": len(reports),
        "total_mutants": total_m,
        "killed_mutants": killed_m,
        "overall_kill_rate": overall_rate,
        "tasks": [r.to_dict() for r in reports],
    }
    out_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return reports
