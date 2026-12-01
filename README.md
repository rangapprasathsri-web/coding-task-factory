# Coding Task Factory — Innodata Frontier AI Hackathon 2026 (Track 1)

Automated, repeatable pipeline that analyzes `pallets/click` at a pinned baseline commit, generates 5 substantively distinct feature-development coding tasks across 5 behavioral variation axes, packages them in Harbor v0.25.x format, validates `nop == 0.0` and `oracle == 1.0` inside Docker, and verifies test-suite quality via AST mutation testing.

## Quickstart

```bash
cd coding-task-factory
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e . --no-deps
```

## End-to-End Execution

```bash
./run_demo.sh
```

Or run individual stages via `task-factory`:

```bash
task-factory analyze --repo baselines/click
task-factory generate --provider auto --spec-dir specs --repo baselines/click --out generated_tasks
task-factory check-structure --tasks-dir generated_tasks
task-factory validate --tasks-dir generated_tasks --runs-dir validation_evidence/runs --report validation_evidence/validation_report.json
task-factory mutate --tasks-dir generated_tasks --repo baselines/click --report validation_evidence/mutation_report.json
```

## Documentation

- [Technical Explanation](docs/TECHNICAL_EXPLANATION.md)
- [Demo Walkthrough Script](docs/DEMO_SCRIPT.md)
- [Submission Deck Content (11 Slides)](docs/SUBMISSION_DECK_CONTENT.md)
- [Failure Cases & Automated Fixes](validation_evidence/failure_cases_and_fixes.md)

