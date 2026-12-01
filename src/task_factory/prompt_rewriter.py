"""Automatic Prompt & Spec Rewriter Agent (runs BEFORE task synthesis)."""

from __future__ import annotations

import json
import re
from pathlib import Path

from task_factory.models import RepoSnapshot, RewrittenPromptSpec
from task_factory.variation_engine import VARIATION_AXES, VariationAxis

RAW_SEED_PROMPTS: dict[str, tuple[str, str]] = {
    "parameter_validation": (
        "mutually-exclusive-options",
        "Add support for mutually exclusive CLI options in Click so users cannot pass conflicting flags together.",
    ),
    "help_introspection": (
        "json-schema-help-export",
        "Add a way to export a Click command or group structure as a JSON-serializable schema dictionary without changing --help.",
    ),
    "env_precedence": (
        "prefixed-envvar-resolution",
        "Allow Click Context to resolve flat PREFIX_PARAM environment variables across commands and subcommands.",
    ),
    "group_dispatch": (
        "group-command-aliases",
        "Support subcommand aliases on Click Command and Group so users can invoke commands by short aliases.",
    ),
    "completion_ergonomics": (
        "completion-candidate-ranking",
        "Add priority metadata to Click CompletionItem and rank shell completion candidates deterministically.",
    ),
}

_LEAKAGE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"diff --git", re.IGNORECASE),
    re.compile(r"@@\s*-\d+"),
    re.compile(r"\bline\s+\d+\b", re.IGNORECASE),
    re.compile(r"\.py:\d+\b"),
    re.compile(r"\+\+\+\s+b/"),
    re.compile(r"---\s+a/"),
)


def check_prompt_leakage(text: str) -> bool:
    """Return True if rewritten prompt has zero patch diffs, line numbers, or leakage."""
    if not text or not text.strip():
        return False
    return not any(pat.search(text) for pat in _LEAKAGE_PATTERNS)


def _deterministic_rewrite(
    axis: VariationAxis,
    slug: str,
    raw_seed: str,
    snapshot: RepoSnapshot,
) -> str:
    """Transform a raw seed prompt into an unambiguous engineering specification."""
    specs_by_axis = {
        "parameter_validation": (
            "## Feature Specification: Mutually Exclusive Option Groups\n"
            "### Objective\n"
            f"{raw_seed}\n\n"
            "### Public API & CLI Surface\n"
            "- Extend `click.Option.__init__` with `mutually_exclusive: Sequence[str] = ()`, "
            "stored as `self.mutually_exclusive: tuple[str, ...] = tuple(mutually_exclusive)`.\n"
            "- Validate constraints in `Command.parse_args(ctx, args)` after all parameters are processed.\n\n"
            "### Error Handling & Edge Cases\n"
            "- Trigger conflict checks only when both options have `ParameterSource.COMMANDLINE`.\n"
            "- Raise `click.UsageError` with `ctx=ctx` and message: "
            "`\"Illegal usage: option '<opt>' cannot be used together with '<other>'.\"`.\n"
            "- Options supplied via defaults or environment variables must not trigger conflicts.\n\n"
            "### Backward Compatibility & Acceptance Criteria\n"
            "- Existing `Option` and `Command.parse_args` behavior when `mutually_exclusive` is empty must remain unchanged."
        ),
        "help_introspection": (
            "## Feature Specification: Structured JSON Command Schema Export\n"
            "### Objective\n"
            f"{raw_seed}\n\n"
            "### Public API & CLI Surface\n"
            "- Add `Command.to_schema_dict(self, ctx: Context | None = None) -> dict[str, Any]` "
            "returning `name`, `help`, `short_help`, `hidden`, `deprecated`, and `params`.\n"
            "- Each parameter entry includes `name`, `param_type`, `type`, `required`, `multiple`, `opts`, `default`, and `help`.\n"
            "- Add `Group.to_schema_dict(self, ctx: Context | None = None) -> dict[str, Any]` "
            "extending the command schema with recursive `commands` mapping.\n\n"
            "### Error Handling & Edge Cases\n"
            "- Create a default `Context` when `ctx is None`; convert `UNSET` or callable defaults to `None` for JSON serializability.\n\n"
            "### Backward Compatibility & Acceptance Criteria\n"
            "- Default `--help` output and `to_info_dict` must remain completely unchanged."
        ),
        "env_precedence": (
            "## Feature Specification: Flat Prefix-Scoped Environment Variable Resolution\n"
            "### Objective\n"
            f"{raw_seed}\n\n"
            "### Public API & CLI Surface\n"
            "- Extend `Context.__init__` with `envvar_prefix: str | None = None`, normalized with "
            "`.upper().replace(\"-\", \"_\")` and inherited from `parent.envvar_prefix` without appending subcommand names.\n"
            "- In `Option.resolve_envvar_value(ctx)`, fall back to `os.environ.get(f\"{ctx.envvar_prefix}_{self.name.upper()}\")` "
            "when `self.allow_from_autoenv` is True.\n\n"
            "### Error Handling & Edge Cases\n"
            "- Precedence order: explicit CLI args > `self.envvar` > `ctx.auto_envvar_prefix` > `ctx.envvar_prefix` > default.\n"
            "- Respect `allow_from_autoenv=False` and empty string envvars.\n\n"
            "### Backward Compatibility & Acceptance Criteria\n"
            "- Existing `auto_envvar_prefix` and `ParameterSource.ENVIRONMENT` tracking must remain intact."
        ),
        "group_dispatch": (
            "## Feature Specification: Subcommand Aliases in Command Groups\n"
            "### Objective\n"
            f"{raw_seed}\n\n"
            "### Public API & CLI Surface\n"
            "- Extend `Command.__init__` with `aliases: Sequence[str] = ()`, stored as `self.aliases: tuple[str, ...]`.\n"
            "- Update `Group.get_command(ctx, cmd_name)` to fall back to matching `cmd.aliases` when primary lookup misses.\n"
            "- Update `Group.format_commands(ctx, formatter)` to append `(aliases: a, b)` to help text when aliases exist.\n\n"
            "### Error Handling & Edge Cases\n"
            "- Unknown command names matching neither primary names nor aliases must still fail with `NoSuchCommand` (exit code 2).\n\n"
            "### Backward Compatibility & Acceptance Criteria\n"
            "- Commands without aliases must render identically to baseline."
        ),
        "completion_ergonomics": (
            "## Feature Specification: Priority-Aware Shell Completion Candidate Ranking\n"
            "### Objective\n"
            f"{raw_seed}\n\n"
            "### Public API & CLI Surface\n"
            "- Extend `CompletionItem.__init__` with `priority: int = 0` (included in `__slots__`).\n"
            "- Update `ShellComplete.get_completions(args, incomplete)` to stably sort candidates by "
            "`(-priority, 0 if str(value).startswith(incomplete) else 1)` when `incomplete` is non-empty or any `priority != 0`.\n\n"
            "### Error Handling & Edge Cases\n"
            "- Preserve relative insertion order among candidates with equal `(priority, prefix_match)`.\n\n"
            "### Backward Compatibility & Acceptance Criteria\n"
            "- Default completion ordering when `incomplete == \"\"` and all priorities are `0` must remain unchanged."
        ),
    }
    body = specs_by_axis.get(axis.axis_id, f"{raw_seed}\n\nTarget repo: {snapshot.repo_name}")
    return body


def rewrite_prompt(
    axis: VariationAxis,
    snapshot: RepoSnapshot,
    provider: str = "spec",
    raw_seed_override: str | None = None,
) -> RewrittenPromptSpec:
    """Rewrite a raw seed prompt into an unambiguous, leakage-free specification."""
    slug, default_seed = RAW_SEED_PROMPTS[axis.axis_id]
    raw_seed = raw_seed_override or default_seed

    if provider in ("spec", "mock", "deterministic"):
        rewritten = _deterministic_rewrite(axis, slug, raw_seed, snapshot)
    elif provider == "anthropic":
        import anthropic

        client = anthropic.Anthropic()
        msg = client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=2048,
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Rewrite this raw feature idea for {snapshot.repo_name} ({axis.label}) "
                        f"into an unambiguous engineering spec with CLI/API surface, edge cases, "
                        f"error types, and acceptance criteria. Do NOT include diffs or line numbers.\n\n"
                        f"Raw idea: {raw_seed}"
                    ),
                }
            ],
        )
        rewritten = "".join(
            b.text for b in msg.content if getattr(b, "type", "") == "text"
        ).strip()
    elif provider == "gemini":
        from google import genai

        client = genai.Client()
        resp = client.models.generate_content(
            model="gemini-2.5-pro",
            contents=(
                f"Rewrite this raw feature idea for {snapshot.repo_name} ({axis.label}) "
                f"into an unambiguous engineering spec without diffs or line numbers:\n{raw_seed}"
            ),
        )
        rewritten = (resp.text or "").strip()
    elif provider == "openai":
        import openai

        client = openai.OpenAI()
        resp = client.chat.completions.create(
            model="gpt-4.1",
            messages=[
                {
                    "role": "user",
                    "content": (
                        f"Rewrite this raw feature idea for {snapshot.repo_name} ({axis.label}) "
                        f"into an unambiguous engineering spec without diffs or line numbers:\n{raw_seed}"
                    ),
                }
            ],
        )
        rewritten = (resp.choices[0].message.content or "").strip()
    else:
        rewritten = _deterministic_rewrite(axis, slug, raw_seed, snapshot)

    leakage_ok = check_prompt_leakage(rewritten)
    if not leakage_ok:
        raise ValueError(
            f"Rewritten prompt for {axis.axis_id!r} failed leakage check "
            "(contains diff markers or line numbers)."
        )

    return RewrittenPromptSpec(
        variation_axis=axis.axis_id,
        slug=slug,
        raw_seed_prompt=raw_seed,
        rewritten_prompt=rewritten,
        leakage_check_passed=leakage_ok,
    )


def rewrite_all_axes(
    snapshot: RepoSnapshot,
    provider: str = "spec",
    log_path: str | Path | None = None,
) -> list[RewrittenPromptSpec]:
    """Run the Prompt Rewriter Agent across all 5 variation axes and optionally log JSON."""
    results = [rewrite_prompt(axis, snapshot, provider=provider) for axis in VARIATION_AXES]
    if log_path is not None:
        out = Path(log_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "repo": snapshot.repo_name,
            "base_commit": snapshot.base_commit,
            "provider": provider,
            "total_rewrites": len(results),
            "all_leakage_checks_passed": all(r.leakage_check_passed for r in results),
            "rewrites": [r.to_dict() for r in results],
        }
        out.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return results

