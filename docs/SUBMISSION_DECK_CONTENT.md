# Innodata Frontier AI Hackathon 2026 — Submission Deck Content (11 Slides)

## Slide 1: Title & Team Info
- **Title:** Coding Task Factory: Automated Harbor v0.25.x Feature-Benchmark Generator
- **Track:** Track 1 — Coding Task Factory
- **Target Repository:** `pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- **Environment:** Python 3.14 / 3.12-slim, Harbor `0.25.0`, Docker `29.10.1`

## Slide 2: Brief About the Idea
- An end-to-end, deterministic pipeline (`src/task_factory/`) that converts a pinned open-source repository into **Harbor v0.25.x-compliant, Docker-validated feature-development coding tasks**.
- Eliminates manual task authoring bottlenecks while guaranteeing **zero baseline pass**, **100% oracle pass**, **zero regression breakage**, and **100% mutation-tested feature suites**.

## Slide 3: Opportunity & USP
- **Problem:** Frontier coding agents saturate static bug-fix benchmarks; high-signal *feature-development* benchmarks are expensive to author and often suffer from flaky tests, patch leaks, or weak assertions.
- **USP:**
  1. **5-Axis Behavioral Variation Engine** guarantees structural & behavioral diversity (never cosmetic rewording).
  2. **Pre-Packaging Self-Repair Gate** verifies `git apply`, baseline failure, and `pass_to_pass` regressions locally before Docker packaging.
  3. **Automated AST Mutation Gate** proves every feature test suite actually catches broken implementations (`100%` kill rate).

## Slide 4: Key Features
- AST-based repository indexer (`repo_analyzer.py`)
- Programmatic 5-axis diversity & anti-bugfix/anti-leak guardrails (`variation_engine.py`)
- **Automatic Prompt & Spec Rewriter Agent** (`prompt_rewriter.py`) with leakage guard & `prompt_rewrites.json` audit log
- Pluggable synthesis (`anthropic`, `gemini`, `openai`, `spec`, `mock`) with 3-round self-repair (`llm_client.py`)
- Harbor `0.25.x` (`schema_version = "1.4"`) builder & structure checker (`harbor_builder.py`)
- Automated `nop` / `oracle` Docker runner (`validator.py`) & AST mutator (`mutation_tester.py`)

## Slide 5: Process Flow
`Baseline Repo (pallets/click @ cf19179e...)` → `AST & Test Inventory` → `Prompt Rewriter Agent (Raw -> Rewritten Spec + Leakage Check)` → `5-Axis Spec Synthesis` → `Local Temp-Copy Verify & Repair` → `Harbor v0.25.x Packaging` → `Docker Harbor Validation (nop=0.0, oracle=1.0)` → `AST Mutation Testing (100% Killed)`

## Slide 6: CLI / Dashboard Wireframe
```text
$ task-factory generate --provider auto --spec-dir specs --repo baselines/click --out generated_tasks
$ task-factory validate --tasks-dir generated_tasks --runs-dir validation_evidence/runs
  completion-candidate-ranking : nop=0.0  oracle=1.0  PASS
  group-command-aliases        : nop=0.0  oracle=1.0  PASS
  json-schema-help-export      : nop=0.0  oracle=1.0  PASS
  mutually-exclusive-options   : nop=0.0  oracle=1.0  PASS
  prefixed-envvar-resolution   : nop=0.0  oracle=1.0  PASS
$ task-factory mutate --tasks-dir generated_tasks --repo baselines/click
  24/24 AST mutants killed (100.0%)
```

## Slide 7: Architecture Diagram
```
+------------------+     +--------------------+     +--------------------+
| repo_analyzer.py | --> | variation_engine.py| --> | prompt_rewriter.py |
| (AST + Git SHA)  |     | (5 Axes + Guards)  |     | (Raw->Spec+LeakChk)|
+------------------+     +--------------------+     +--------------------+
                                                              |
                                                              v
+------------------+     +--------------------+     +--------------------+
|mutation_tester.py| <-- |    validator.py    | <-- |   llm_client.py    |
| (AST Kill Rate)  |     | (Harbor nop/oracle)|     | (Synthesis+Repair) |
+------------------+     +--------------------+     +--------------------+
                                                              ^
                                                              |
                                                    +--------------------+
                                                    | harbor_builder.py  |
                                                    | (Task v1.4 Emit)   |
                                                    +--------------------+
```

## Slide 8: Tech Stack
- **Language & Packaging:** Python 3.10+ (`pyproject.toml`, `ast`, `tomllib`)
- **Benchmark Harness:** `harbor==0.25.0`, Docker `29.10.1` (`python:3.12-slim`)
- **Test Runner:** `pytest 9.2.0`
- **LLM Integrations:** `anthropic`, `google-genai`, `openai`, plus `spec` & `mock` providers

## Slide 9: Cost Estimate
- **Local / `--provider spec`:** \$0.00 API cost; ~2 minutes total Docker build + 10 Harbor validation runs.
- **API-Driven (`anthropic` / `gemini` / `openai`):** ~15K–25K tokens per 5-task batch (including up to 3 repair retries), typically < \$0.25 per 5-task batch.

## Slide 10: Deliverables
- `src/task_factory/` (modular CLI package) & `tests/test_pipeline.py` (100% passing)
- `generated_tasks/` (5 Harbor `0.25.x` tasks pinned to `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`)
- `validation_evidence/validation_report.json`, `mutation_report.json`, `runs/`, `failure_cases_and_fixes.md`
- `docs/TECHNICAL_EXPLANATION.md`, `docs/DEMO_SCRIPT.md`, `docs/SUBMISSION_DECK_CONTENT.md`

## Slide 11: Real Validation Results
| Task Slug | Variation Axis | `nop` | `oracle` | Mutation Kill Rate |
| --- | --- | ---: | ---: | ---: |
| `mutually-exclusive-options` | `parameter_validation` | `0.0` | `1.0` | `100.0%` (`5/5`) |
| `json-schema-help-export` | `help_introspection` | `0.0` | `1.0` | `100.0%` (`5/5`) |
| `prefixed-envvar-resolution` | `env_precedence` | `0.0` | `1.0` | `100.0%` (`5/5`) |
| `group-command-aliases` | `group_dispatch` | `0.0` | `1.0` | `100.0%` (`5/5`) |
| `completion-candidate-ranking` | `completion_ergonomics` | `0.0` | `1.0` | `100.0%` (`4/4`) |

