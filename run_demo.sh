#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT_DIR"

if [[ -d ".venv" ]]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

echo "=== 1. Unit Tests ==="
pytest -v

echo "=== 2. Analyze Baseline Repository ==="
task-factory analyze --repo baselines/click --out validation_evidence/repo_snapshot.json

echo "=== 3. Prompt Rewriter Agent (Raw -> Spec) ==="
task-factory rewrite --provider auto --repo baselines/click --out validation_evidence/prompt_rewrites.json

echo "=== 4. Generate 5 Harbor Tasks ==="
task-factory generate --provider auto --spec-dir specs --repo baselines/click --out generated_tasks

echo "=== 5. Structure Check ==="
task-factory check-structure --tasks-dir generated_tasks

echo "=== 6. Harbor Docker Validation (nop + oracle) ==="
task-factory validate --tasks-dir generated_tasks --runs-dir validation_evidence/runs --report validation_evidence/validation_report.json

echo "=== 7. AST Mutation Testing ==="
task-factory mutate --tasks-dir generated_tasks --repo baselines/click --report validation_evidence/mutation_report.json

echo "=== Pipeline Complete ==="

