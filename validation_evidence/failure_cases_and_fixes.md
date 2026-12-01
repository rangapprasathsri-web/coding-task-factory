# Failure Cases & Automated Fixes

This document records real failures encountered during pipeline development, task generation, Harbor Docker validation, and AST mutation testing on `pallets/click` (`8.5.1`, commit `cf19179e8e2fd54c601378cec9e0d21bb12b6fb1`), along with the root cause and fix applied.

## 1. Corrupt Unified Diff Hunk Line Counts (`git apply` Failure)
- **Stage:** `task-factory generate` (`verify_and_repair_spec`)
- **Observed Error:**
  - `json-schema-help-export`: `error: corrupt patch at .../reference.patch:42` and `:64`
  - `completion-candidate-ranking`: `error: corrupt patch at .../reference.patch:45`
- **Root Cause:** Unified diff hunk headers (`@@ -old,count +new,count @@`) had off-by-one line counts relative to the exact context and added lines.
- **Fix:** The pipeline's pre-packaging `git apply --check` / `git apply` gate in `llm_client.py` (`verify_and_repair_spec`) caught the corrupt patches immediately in an isolated temp copy before emitting Harbor folders. Hunk headers were corrected (`@@ -1088,6 +1088,37 @@`, `@@ -1800,6 +1831,21 @@`, `@@ -362,7 +364,17 @@`) and verified cleanly.

## 2. Completion Ordering Regression in `tests/test_shell_completion.py`
- **Stage:** `task-factory generate` (`pass_to_pass` regression gate)
- **Observed Error:** 7 tests in `tests/test_shell_completion.py` failed (`test_command`, `test_group`, `test_nested_group`, `test_group_command_same_option`, `test_option_flag`, `test_choice_case_sensitive`) because alphabetical tie-breaking reordered `['-t', '--test', '--help']` to `['--help', '--test', '-t']`.
- **Root Cause:** `ShellComplete.get_completions` sorted by `(-priority, prefix_match, str(item.value))`, which broke insertion-order guarantees for equal-rank candidates.
- **Fix:** Removed the alphabetical tie-breaker and relied on Python's stable `sorted()` keyed by `(-priority, 0 if starts_with_incomplete else 1)`. Re-running `verify_and_repair_spec` passed all 167 `tests/test_shell_completion.py` tests and all new feature tests.

## 3. Harbor `0.25.0` `task.name` Format Validation Error
- **Stage:** `task-factory validate` (`harbor run`)
- **Observed Error:** `ValueError: Either datasets or tasks must be provided.` Inside `Harbor`: `Task.is_valid_dir(...)` returned `False` because `task.name` failed Pydantic validation (`Package name must be in 'org/name' format... Got: mutually-exclusive-options`).
- **Root Cause:** Harbor `0.25.0` requires `task.name` in `task.toml` to follow `org/name` format rather than a bare slug.
- **Fix:** Updated `harbor_builder.py` (`_render_task_toml`) to emit `name = "innodata-ctf/{spec.slug}"`. Re-ran `Task.is_valid_dir` (all 5 `True`) and `harbor run` (`nop=0.0`, `oracle=1.0` across all 5 tasks).

## 4. Docker Socket Group Membership in Non-Interactive Shell
- **Stage:** `task-factory validate` (`docker info`)
- **Observed Error:** `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock` even though `srirangapprasath` was present in `/etc/group` under `docker`.
- **Root Cause:** The active shell session had not refreshed its supplementary groups after `usermod -aG docker`.
- **Fix:** Updated `validator.py` to probe `docker info` and automatically wrap `harbor run` with `sg docker -c ...` when the current process lacks the `docker` supplementary group.

## 5. AST Mutation Scope Bleeding into Unchanged Context Lines
- **Stage:** `task-factory mutate`
- **Observed Error:** Initial mutation runs reported 60%–80% kill rates because `abs(lineno - tl) <= 3` mutated unchanged neighbor lines (e.g., `show_choices: bool = True`, `to_info_dict`).
- **Root Cause:** Mutating unchanged context lines tests unrelated Click parameters rather than the newly added feature code.
- **Fix:** Restricted `mutation_tester.py` `_in_scope` to exact `lineno in target_lines` from `reference.patch`, added `UnaryOp` (`USub`) and `Compare` mutators, and added a test for `incomplete=""` with non-zero `priority` in `completion-candidate-ranking`.

