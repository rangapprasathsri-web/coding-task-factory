"""CLI entrypoint for the Coding Task Factory pipeline."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from task_factory.harbor_builder import build_harbor_task, validate_harbor_structure
from task_factory.llm_client import (
    collect_source_excerpts,
    get_provider,
    verify_and_repair_spec,
)
from task_factory.mutation_tester import mutate_all_tasks
from task_factory.prompt_rewriter import rewrite_all_axes
from task_factory.repo_analyzer import analyze_repo
from task_factory.validator import validate_all_tasks
from task_factory.variation_engine import validate_task_specs


def _cmd_analyze(args: argparse.Namespace) -> int:
    snapshot = analyze_repo(args.repo)
    if args.out:
        Path(args.out).write_text(json.dumps(snapshot.to_dict(), indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(snapshot.to_dict(), indent=2))
    return 0


def _cmd_rewrite(args: argparse.Namespace) -> int:
    snapshot = analyze_repo(args.repo)
    provider_name = args.provider
    if provider_name == "auto":
        from task_factory.llm_client import detect_provider

        provider_name = detect_provider()
    rewrites = rewrite_all_axes(snapshot, provider=provider_name, log_path=args.out)
    for r in rewrites:
        print(
            f"{r.variation_axis} ({r.slug}): "
            f"leakage_check_passed={r.leakage_check_passed}"
        )
    return 0


def _cmd_generate(args: argparse.Namespace) -> int:
    snapshot = analyze_repo(args.repo)
    provider = get_provider(args.provider, spec_dir=args.spec_dir)
    rewrite_all_axes(
        snapshot,
        provider=provider.name,
        log_path=args.rewrites_log,
    )
    excerpts = collect_source_excerpts(args.repo)
    specs = provider.synthesize_all(snapshot, excerpts)
    validate_task_specs(specs, require_all_axes=not args.allow_partial)

    verified_specs = []
    for spec in specs:
        if args.skip_local_verify:
            verified_specs.append(spec)
        else:
            verified = verify_and_repair_spec(
                spec,
                repo_path=args.repo,
                provider=provider,
                snapshot=snapshot,
                max_repairs=args.max_repairs,
            )
            verified_specs.append(verified)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for spec in verified_specs:
        task_dir = build_harbor_task(
            spec,
            base_commit=snapshot.base_commit,
            out_dir=out_dir,
            repo_name=snapshot.repo_name,
            license_name=snapshot.license_name,
        )
        errors = validate_harbor_structure(task_dir)
        if errors:
            print(f"Structure errors in {task_dir}: {errors}", file=sys.stderr)
            return 1
        print(f"Built Harbor task: {task_dir}")
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    results = validate_all_tasks(
        tasks_dir=args.tasks_dir,
        runs_dir=args.runs_dir,
        report_path=args.report,
    )
    for r in results:
        print(f"{r.slug}: nop={r.nop_reward} oracle={r.oracle_reward} passed={r.passed}")
    return 0 if all(r.passed for r in results) else 1


def _cmd_mutate(args: argparse.Namespace) -> int:
    reports = mutate_all_tasks(
        tasks_dir=args.tasks_dir,
        baseline_repo=args.repo,
        report_path=args.report,
    )
    for r in reports:
        print(
            f"{r.slug}: {r.killed_mutants}/{r.total_mutants} killed "
            f"(rate={r.kill_rate:.1%})"
        )
    return 0


def _cmd_check_structure(args: argparse.Namespace) -> int:
    tasks_root = Path(args.tasks_dir)
    all_ok = True
    for td in sorted(p for p in tasks_root.iterdir() if p.is_dir()):
        errs = validate_harbor_structure(td)
        if errs:
            all_ok = False
            print(f"FAIL {td.name}: {errs}", file=sys.stderr)
        else:
            print(f"OK   {td.name}")
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="task-factory",
        description="Automated Harbor v0.25.x Coding Task Factory",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_analyze = sub.add_parser("analyze", help="Analyze baseline repository")
    p_analyze.add_argument("--repo", default="baselines/click")
    p_analyze.add_argument("--out", default="")
    p_analyze.set_defaults(func=_cmd_analyze)

    p_rewrite = sub.add_parser("rewrite", help="Run Prompt Rewriter Agent across 5 axes")
    p_rewrite.add_argument("--provider", default="auto", choices=["auto", "anthropic", "gemini", "openai", "spec", "mock"])
    p_rewrite.add_argument("--repo", default="baselines/click")
    p_rewrite.add_argument("--out", default="validation_evidence/prompt_rewrites.json")
    p_rewrite.set_defaults(func=_cmd_rewrite)

    p_gen = sub.add_parser("generate", help="Generate Harbor task packages")
    p_gen.add_argument("--provider", default="auto", choices=["auto", "anthropic", "gemini", "openai", "spec", "mock"])
    p_gen.add_argument("--spec-dir", default="specs")
    p_gen.add_argument("--repo", default="baselines/click")
    p_gen.add_argument("--out", default="generated_tasks")
    p_gen.add_argument("--rewrites-log", default="validation_evidence/prompt_rewrites.json")
    p_gen.add_argument("--max-repairs", type=int, default=3)
    p_gen.add_argument("--allow-partial", action="store_true")
    p_gen.add_argument("--skip-local-verify", action="store_true")
    p_gen.set_defaults(func=_cmd_generate)

    p_val = sub.add_parser("validate", help="Run Harbor nop + oracle validation")
    p_val.add_argument("--tasks-dir", default="generated_tasks")
    p_val.add_argument("--runs-dir", default="validation_evidence/runs")
    p_val.add_argument("--report", default="validation_evidence/validation_report.json")
    p_val.set_defaults(func=_cmd_validate)

    p_mut = sub.add_parser("mutate", help="Run AST mutation tests")
    p_mut.add_argument("--tasks-dir", default="generated_tasks")
    p_mut.add_argument("--repo", default="baselines/click")
    p_mut.add_argument("--report", default="validation_evidence/mutation_report.json")
    p_mut.set_defaults(func=_cmd_mutate)

    p_chk = sub.add_parser("check-structure", help="Check Harbor task directory structure")
    p_chk.add_argument("--tasks-dir", default="generated_tasks")
    p_chk.set_defaults(func=_cmd_check_structure)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

