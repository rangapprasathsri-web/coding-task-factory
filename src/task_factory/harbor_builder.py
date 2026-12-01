"""Harbor v0.25.x task directory builder and structure validator."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from task_factory.models import TaskSpec


class HarborBuildError(RuntimeError):
    """Raised when building or checking a Harbor task directory fails."""


def _make_executable(path: Path) -> None:
    mode = path.stat().st_mode
    path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


def _render_task_toml(
    spec: TaskSpec,
    base_commit: str,
    repo_name: str = "pallets/click",
    license_name: str = "BSD-3-Clause",
) -> str:
    escaped_desc = spec.summary.replace('"', '\\"')
    escaped_title = spec.title.replace('"', '\\"')
    tags_toml = ", ".join(f'"{t}"' for t in (spec.tags or [spec.variation_axis]))
    return (
        'schema_version = "1.4"\n\n'
        "[task]\n"
        f'name = "innodata-ctf/{spec.slug}"\n'
        f'title = "{escaped_title}"\n'
        f'description = "{escaped_desc}"\n\n'
        "[metadata]\n"
        f'repo = "{repo_name}"\n'
        f'base_commit = "{base_commit}"\n'
        f'license = "{license_name}"\n'
        f'variation_axis = "{spec.variation_axis}"\n'
        f'difficulty = "{spec.difficulty}"\n'
        f"tags = [{tags_toml}]\n\n"
        "[verifier]\n"
        "timeout_sec = 300.0\n\n"
        "[agent]\n"
        "timeout_sec = 600.0\n\n"
        "[environment]\n"
        'workdir = "/app"\n'
        "build_timeout_sec = 600.0\n"
    )


def _render_dockerfile(base_commit: str) -> str:
    return (
        "FROM python:3.12-slim\n\n"
        "RUN apt-get update && apt-get install -y --no-install-recommends git \\\n"
        "    && rm -rf /var/lib/apt/lists/*\n\n"
        "WORKDIR /app\n"
        "RUN git clone https://github.com/pallets/click.git /app \\\n"
        f"    && git checkout {base_commit} \\\n"
        "    && pip install --no-cache-dir -e . \\\n"
        "    && pip install --no-cache-dir pytest\n"
    )


def _render_solve_sh() -> str:
    return (
        "#!/usr/bin/env bash\n"
        "set -euo pipefail\n"
        "cd /app\n"
        "git apply /solution/reference.patch\n"
    )


def _render_test_sh(feature_test_rel: str) -> str:
    test_basename = Path(feature_test_rel).name
    return (
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n\n"
        "mkdir -p /logs/verifier\n"
        "cd /app\n\n"
        f"cp /tests/{test_basename} /app/{feature_test_rel}\n\n"
        "python3 - <<'PY'\n"
        "import json\n"
        "import subprocess\n"
        "import sys\n"
        "from pathlib import Path\n\n"
        "reward_path = Path('/logs/verifier/reward.txt')\n"
        "pass_to_pass = json.loads(Path('/tests/pass_to_pass.json').read_text())\n"
        "fail_to_pass = json.loads(Path('/tests/fail_to_pass.json').read_text())\n\n"
        "if pass_to_pass:\n"
        "    p2p = subprocess.run(['pytest', '-q', *pass_to_pass], cwd='/app')\n"
        "    if p2p.returncode != 0:\n"
        "        print('Regression test failed; reward=0.0')\n"
        "        reward_path.write_text('0.0\\n')\n"
        "        sys.exit(0)\n\n"
        "total = len(fail_to_pass)\n"
        "if total == 0:\n"
        "    reward_path.write_text('0.0\\n')\n"
        "    sys.exit(0)\n\n"
        "passed = 0\n"
        "for node_id in fail_to_pass:\n"
        "    res = subprocess.run(['pytest', '-q', node_id], cwd='/app')\n"
        "    if res.returncode == 0:\n"
        "        passed += 1\n\n"
        "if passed == total:\n"
        "    reward = '1.0'\n"
        "elif passed == 0:\n"
        "    reward = '0.0'\n"
        "else:\n"
        "    reward = f'{passed / total:.4f}'\n\n"
        "print(f'fail_to_pass: {passed}/{total} -> reward={reward}')\n"
        "reward_path.write_text(f'{reward}\\n')\n"
        "PY\n"
    )


def build_harbor_task(
    spec: TaskSpec,
    base_commit: str,
    out_dir: str | Path,
    repo_name: str = "pallets/click",
    license_name: str = "BSD-3-Clause",
) -> Path:
    """Emit a standardized Harbor v0.25.x task directory."""
    task_dir = Path(out_dir) / spec.slug
    env_dir = task_dir / "environment"
    sol_dir = task_dir / "solution"
    tests_dir = task_dir / "tests"

    for d in (task_dir, env_dir, sol_dir, tests_dir):
        d.mkdir(parents=True, exist_ok=True)

    (task_dir / "instruction.md").write_text(
        spec.instruction_md.rstrip() + "\n", encoding="utf-8"
    )
    (task_dir / "task.toml").write_text(
        _render_task_toml(spec, base_commit, repo_name, license_name),
        encoding="utf-8",
    )
    (env_dir / "Dockerfile").write_text(
        _render_dockerfile(base_commit), encoding="utf-8"
    )

    patch_text = spec.reference_patch
    if not patch_text.endswith("\n"):
        patch_text += "\n"
    (sol_dir / "reference.patch").write_text(patch_text, encoding="utf-8")

    solve_sh = sol_dir / "solve.sh"
    solve_sh.write_text(_render_solve_sh(), encoding="utf-8")
    _make_executable(solve_sh)

    test_basename = Path(spec.feature_test_filename).name
    (tests_dir / test_basename).write_text(
        spec.feature_test_code.rstrip() + "\n", encoding="utf-8"
    )
    (tests_dir / "fail_to_pass.json").write_text(
        json.dumps(spec.fail_to_pass, indent=2) + "\n", encoding="utf-8"
    )
    (tests_dir / "pass_to_pass.json").write_text(
        json.dumps(spec.pass_to_pass, indent=2) + "\n", encoding="utf-8"
    )

    test_sh = tests_dir / "test.sh"
    test_sh.write_text(
        _render_test_sh(spec.feature_test_filename), encoding="utf-8"
    )
    _make_executable(test_sh)

    return task_dir


def validate_harbor_structure(task_dir: str | Path) -> list[str]:
    """Return a list of structural errors for a Harbor task folder (empty if valid)."""
    root = Path(task_dir)
    errors: list[str] = []

    required_files = [
        "instruction.md",
        "task.toml",
        "environment/Dockerfile",
        "solution/solve.sh",
        "solution/reference.patch",
        "tests/test.sh",
        "tests/fail_to_pass.json",
        "tests/pass_to_pass.json",
    ]
    for rel in required_files:
        p = root / rel
        if not p.is_file():
            errors.append(f"Missing required file: {rel}")

    for exec_rel in ("solution/solve.sh", "tests/test.sh"):
        p = root / exec_rel
        if p.is_file() and not os.access(p, os.X_OK):
            errors.append(f"File is not executable: {exec_rel}")

    test_files = list((root / "tests").glob("test_feature_*.py")) if (root / "tests").exists() else []
    if not test_files:
        errors.append("Missing tests/test_feature_*.py module")

    toml_path = root / "task.toml"
    if toml_path.is_file():
        import tomllib

        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        if data.get("schema_version") != "1.4":
            errors.append(f"task.toml schema_version must be '1.4', got {data.get('schema_version')!r}")
        meta = data.get("metadata", {})
        base_commit = meta.get("base_commit", "")
        if len(base_commit) != 40:
            errors.append(f"task.toml metadata.base_commit must be 40 chars, got {base_commit!r}")
        if meta.get("repo") != "pallets/click":
            errors.append(f"task.toml metadata.repo must be 'pallets/click', got {meta.get('repo')!r}")
        if data.get("environment", {}).get("workdir") != "/app":
            errors.append("task.toml environment.workdir must be '/app'")

    return errors
