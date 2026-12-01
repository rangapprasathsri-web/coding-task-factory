# Demo Walkthrough Script (3–5 Minutes)

## 0:00 – 0:30 | Problem & Baseline Verification
1. Open terminal in `coding-task-factory/` and activate `.venv`:
   ```bash
   source .venv/bin/activate
   git -C baselines/click rev-parse HEAD
   git -C baselines/click status --porcelain
   ```
2. Highlight that `baselines/click` is pinned cleanly at `8.5.1` (`cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) and is never modified in place.

## 0:30 – 1:15 | Pipeline Unit Tests & Repository AST Analysis
1. Run the pipeline unit tests:
   ```bash
   pytest -v
   ```
2. Run AST analysis on `baselines/click`:
   ```bash
   task-factory analyze --repo baselines/click --out validation_evidence/repo_snapshot.json
   ```
3. Point out the 5-axis behavioral variation engine (`parameter_validation`, `help_introspection`, `env_precedence`, `group_dispatch`, `completion_ergonomics`) in `src/task_factory/variation_engine.py`.

## 1:15 – 2:30 | Prompt Rewriter Agent, Task Generation & Harbor Packaging
1. Run the Prompt Rewriter Agent and inspect `validation_evidence/prompt_rewrites.json`:
   ```bash
   task-factory rewrite --provider auto --repo baselines/click --out validation_evidence/prompt_rewrites.json
   ```
2. Run generation + local patch/test self-verification + Harbor structure check:
   ```bash
   task-factory generate --provider auto --spec-dir specs --repo baselines/click --out generated_tasks
   task-factory check-structure --tasks-dir generated_tasks
   ```
2. Inspect one generated Harbor task directory (`ls -la generated_tasks/mutually-exclusive-options/`), showing `instruction.md` (no patch leak), `task.toml` (`schema_version = "1.4"`), `environment/Dockerfile`, `solution/solve.sh`, and `tests/test.sh`.

## 2:30 – 3:45 | Real Docker Harbor Validation (`nop` & `oracle`)
1. Run Harbor `0.25.0` validation:
   ```bash
   task-factory validate --tasks-dir generated_tasks --runs-dir validation_evidence/runs --report validation_evidence/validation_report.json
   ```
2. Show `validation_evidence/VALIDATION_SUMMARY.md`: all 5 tasks achieve `nop == 0.0` and `oracle == 1.0` with 0 null rewards.

## 3:45 – 4:30 | AST Mutation Testing & Wrap-Up
1. Run AST mutation testing:
   ```bash
   task-factory mutate --tasks-dir generated_tasks --repo baselines/click --report validation_evidence/mutation_report.json
   ```
2. Show `100.0%` mutant kill rate (`24/24` mutants killed across all 5 tasks) and summarize deliverables.

