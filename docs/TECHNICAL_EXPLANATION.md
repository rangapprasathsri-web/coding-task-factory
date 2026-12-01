# Technical Explanation — Coding Task Factory

## 1. Architecture Overview
The `task_factory` package (`src/task_factory/`) implements a deterministic, repeatable 5-stage pipeline that converts a pinned upstream repository (`pallets/click` at tag `8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`) into Harbor `0.25.x` feature-development benchmark tasks:

1. **Repository Analyzer (`repo_analyzer.py`)**: Verifies clean git state (`git status --porcelain` empty), extracts the 40-char `base_commit`, indexes `src/click/*.py` via Python `ast` (classes, public functions, line counts), and inventories `tests/**/test_*.py` for `pass_to_pass` regression selection.
2. **5-Axis Variation Engine (`variation_engine.py`)**: Enforces 5 substantively distinct behavioral axes (`parameter_validation`, `help_introspection`, `env_precedence`, `group_dispatch`, `completion_ergonomics`) and programmatically rejects duplicate axes, duplicate slugs/titles, bug-fix/exploit keywords, or patch leaks in `instruction.md`.
3. **Pluggable Synthesis & Self-Repair (`llm_client.py`)**: Supports `anthropic`, `gemini`, `openai` (auto-detected from environment variables), `spec` (structured JSON specs synthesized after inspecting the baseline codebase), and `mock` (offline unit tests). Before packaging, `verify_and_repair_spec()` copies `baselines/click` to an isolated temp directory, verifies `fail_to_pass` fails on baseline, applies `reference.patch` via `git apply`, and verifies both `fail_to_pass` and `pass_to_pass` pass (with up to 3 automated LLM repair iterations).
4. **Harbor v0.25.x Builder (`harbor_builder.py`)**: Emits standardized task directories (`instruction.md`, `task.toml` `schema_version = "1.4"`, `environment/Dockerfile` from `python:3.12-slim`, executable `solution/solve.sh` + `reference.patch`, executable `tests/test.sh` + `fail_to_pass.json` + `pass_to_pass.json` + `test_feature_*.py`).
5. **Docker Validator (`validator.py`) & AST Mutation Tester (`mutation_tester.py`)**: Executes real `harbor run` (`nop` and `oracle`) in Docker containers and runs AST-level mutations on newly added/modified lines to verify feature test suites detect broken implementations.

## 2. Key Engineering Decisions & Assumptions
- **Never Modify Baseline In-Place**: All patch verification, mutation testing, and Harbor builds operate on isolated temp copies or container clones checked out to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`.
- **Harbor `0.25.0` `org/name` Package Convention**: `task.toml` uses `name = "innodata-ctf/<slug>"` under `[task]` to satisfy Harbor `0.25.0` `TaskConfig` validation (`Task.is_valid_dir`).
- **Exact Grading Reward Formula in `tests/test.sh`**: Regression (`pass_to_pass`) failures immediately yield `0.0`; otherwise reward equals `passed / total` across `fail_to_pass` node IDs (`1.0` when all pass).
- **Docker Group Auto-Detection**: `validator.py` probes `docker info` and transparently wraps `harbor run` with `sg docker -c ...` if the active shell has not refreshed supplementary group membership.
- **Stable Completion Sorting**: In `completion-candidate-ranking`, `ShellComplete.get_completions` uses Python's stable `sorted()` keyed by `(-priority, prefix_match)` so existing `click` completion order for equal-priority candidates is preserved.

## 3. Declared Models, Tools & Reused Components
- **Baseline Target**: `pallets/click` (`8.5.1`, `BSD-3-Clause`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`).
- **Evaluation Harness**: `harbor==0.25.0` + Docker Engine `29.10.1` (`python:3.12-slim`).
- **Testing & Parsing**: `pytest`, Python stdlib `ast`, `tomllib`, `subprocess`, `tempfile`.
- **LLM SDKs**: `anthropic`, `google-genai`, `openai` (implemented in `llm_client.py`), plus `--provider spec` for deterministic agent-synthesized specs.

