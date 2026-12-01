# Feature: Priority-Aware Shell Completion Candidate Ranking

## Overview
Add priority-aware and prefix-match-first ranking to Click's shell completion pipeline while preserving relative order among equally ranked candidates.

## Requirements
1. `click.shell_completion.CompletionItem.__init__` must accept `priority: int = 0` (and include `"priority"` in `__slots__`), storing `self.priority: int = priority`.
2. In `ShellComplete.get_completions(self, args: list[str], incomplete: str) -> list[CompletionItem[str]]`:
   - Retrieve candidate `CompletionItem` objects from `obj.shell_complete(ctx, incomplete)`.
   - When `items` is non-empty and either `incomplete` is non-empty or any candidate has `priority != 0`, stably sort candidates by:
     1. Higher `priority` first (`-getattr(item, "priority", 0)`),
     2. Exact prefix match on `incomplete` first (`0` if `str(item.value).startswith(incomplete)` else `1`).
   - Relative order among candidates with equal `(priority, prefix_match)` must be preserved (stable sort) so existing option/choice ordering is unaffected.
