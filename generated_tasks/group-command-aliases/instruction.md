# Feature: Subcommand Aliases in Command Groups

## Overview
Add first-class command alias support to `click.Command` and `click.Group`.

## Requirements
1. `Command.__init__` must accept `aliases: Sequence[str] = ()` and store `self.aliases: tuple[str, ...] = tuple(aliases)`.
2. `Group.get_command(self, ctx: Context, cmd_name: str) -> Command | None`:
   - First check `self.commands.get(cmd_name)`.
   - If not found, search `self.commands.values()` and return the first `Command` whose `aliases` contains `cmd_name`.
   - Otherwise return `None`.
3. `Group.format_commands(self, ctx: Context, formatter: HelpFormatter) -> None`:
   - When a subcommand has non-empty `cmd.aliases`, append `f" (aliases: {', '.join(cmd.aliases)})"` to its help text in the formatted command list (or if `help` is empty, use `f"(aliases: {', '.join(cmd.aliases)})"`).
4. Unknown command names that match neither a primary name nor an alias must still fail with `NoSuchCommand` / exit code 2.
