"""Harbor v0.25.x Docker validation runner (nop + oracle)."""

from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from task_factory.models import ValidationResult


def _find_harbor_bin() -> str:
    found = shutil.which("harbor")
    if found:
        return found
    candidate = Path(sys.executable).parent / "harbor"
    if candidate.exists():
        return str(candidate)
    return "harbor"


def _needs_sg_docker() -> bool:
    proc = subprocess.run(
        ["docker", "info"],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode != 0


def _run_harbor_cmd(args: list[str], use_sg_docker: bool) -> subprocess.CompletedProcess[str]:
    if use_sg_docker:
        cmd_str = " ".join(shlex.quote(a) for a in args)
        return subprocess.run(
            ["sg", "docker", "-c", cmd_str],
            capture_output=True,
            text=True,
            check=False,
        )
    return subprocess.run(args, capture_output=True, text=True, check=False)


def _parse_reward(run_root: Path) -> float | None:
    if not run_root.exists():
        return None
    reward_files = sorted(
        run_root.rglob("reward.txt"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for rf in reward_files:
        text = rf.read_text(encoding="utf-8").strip()
        if text:
            try:
                return float(text.splitlines()[-1].strip())
            except ValueError:
                pass

    result_files = sorted(
        run_root.rglob("result.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for jf in result_files:
        try:
            data = json.loads(jf.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        rewards = (
            data.get("verifier_result", {}).get("rewards")
            or data.get("rewards")
            or {}
        )
        if isinstance(rewards, dict) and "reward" in rewards and rewards["reward"] is not None:
            return float(rewards["reward"])
    return None


def validate_task(
    task_dir: Path,
    runs_dir: Path,
    harbor_bin: str | None = None,
    use_sg_docker: bool | None = None,
) -> ValidationResult:
    """Run Harbor nop and oracle agents on a single task directory."""
    slug = task_dir.name
    harbor = harbor_bin or _find_harbor_bin()
    if use_sg_docker is None:
        use_sg_docker = _needs_sg_docker()

    nop_out = runs_dir / slug / "nop"
    oracle_out = runs_dir / slug / "oracle"
    nop_out.mkdir(parents=True, exist_ok=True)
    oracle_out.mkdir(parents=True, exist_ok=True)

    nop_cmd = [
        harbor, "run",
        "-p", str(task_dir),
        "-a", "nop",
        "-k", "1",
        "-o", str(nop_out),
        "--no-delete",
        "-y",
    ]
    oracle_cmd = [
        harbor, "run",
        "-p", str(task_dir),
        "-a", "oracle",
        "-k", "1",
        "-o", str(oracle_out),
        "--no-delete",
        "-y",
    ]

    nop_proc = _run_harbor_cmd(nop_cmd, use_sg_docker)
    nop_reward = _parse_reward(nop_out)

    oracle_proc = _run_harbor_cmd(oracle_cmd, use_sg_docker)
    oracle_reward = _parse_reward(oracle_out)

    errors: list[str] = []
    if nop_reward is None:
        errors.append(f"nop reward is null (rc={nop_proc.returncode})")
    elif nop_reward != 0.0:
        errors.append(f"nop reward expected 0.0, got {nop_reward}")

    if oracle_reward is None:
        errors.append(f"oracle reward is null (rc={oracle_proc.returncode})")
    elif oracle_reward != 1.0:
        errors.append(f"oracle reward expected 1.0, got {oracle_reward}")

    return ValidationResult(
        slug=slug,
        nop_reward=nop_reward,
        oracle_reward=oracle_reward,
        passed=(len(errors) == 0),
        nop_log_dir=str(nop_out),
        oracle_log_dir=str(oracle_out),
        error="; ".join(errors) if errors else None,
    )


def validate_all_tasks(
    tasks_dir: str | Path,
    runs_dir: str | Path,
    report_path: str | Path,
) -> list[ValidationResult]:
    """Validate every task under tasks_dir and write JSON + Markdown reports."""
    tasks_root = Path(tasks_dir)
    runs_root = Path(runs_dir)
    report_file = Path(report_path)
    report_file.parent.mkdir(parents=True, exist_ok=True)

    harbor_bin = _find_harbor_bin()
    use_sg_docker = _needs_sg_docker()

    task_dirs = sorted(p for p in tasks_root.iterdir() if p.is_dir())
    results: list[ValidationResult] = []
    for td in task_dirs:
        res = validate_task(
            td,
            runs_root,
            harbor_bin=harbor_bin,
            use_sg_docker=use_sg_docker,
        )
        results.append(res)

    all_passed = all(r.passed for r in results) and len(results) > 0
    payload = {
        "total_tasks": len(results),
        "passed_tasks": sum(1 for r in results if r.passed),
        "all_passed": all_passed,
        "results": [r.to_dict() for r in results],
    }
    report_file.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    summary_lines = [
        "# Harbor Validation Summary",
        "",
        f"- Total tasks: {len(results)}",
        f"- Passed (`nop == 0.0` and `oracle == 1.0`): {payload['passed_tasks']}/{len(results)}",
        "",
        "| Task Slug | `nop` Reward | `oracle` Reward | Status |",
        "| --- | ---: | ---: | --- |",
    ]
    for r in results:
        status = "PASS" if r.passed else f"FAIL ({r.error})"
        summary_lines.append(
            f"| `{r.slug}` | {r.nop_reward} | {r.oracle_reward} | {status} |"
        )
    summary_path = report_file.parent / "VALIDATION_SUMMARY.md"
    summary_path.write_text("\n".join(summary_lines) + "\n", encoding="utf-8")

    return results

