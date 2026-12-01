# Feature: Flat Prefix-Scoped Environment Variable Resolution

## Overview
Add `envvar_prefix: str | None = None` to `click.Context` so commands and nested subcommands can share a flat `<ENVVAR_PREFIX>_<PARAM_NAME>` environment variable namespace without embedding subcommand names.

## Requirements
1. `Context.__init__` must accept `envvar_prefix: str | None = None`.
   - If `envvar_prefix` is `None` and `parent is not None`, inherit `parent.envvar_prefix` unchanged (do not append `info_name`).
   - Otherwise, normalize `envvar_prefix` with `.upper().replace("-", "_")`.
   - Store the result on `self.envvar_prefix`.
2. In `Option.resolve_envvar_value(self, ctx: Context) -> str | None`:
   - Preserve existing resolution order: explicit `self.envvar` first, then `ctx.auto_envvar_prefix`.
   - If neither yields a value, and `self.allow_from_autoenv` is `True`, `ctx.envvar_prefix` is not `None`, and `self.name` is truthy, look up `os.environ.get(f"{ctx.envvar_prefix}_{self.name.upper()}")` and return it if non-empty.
3. Precedence rules must remain intact: explicit CLI arguments override `envvar_prefix` values, and `envvar_prefix` overrides parameter defaults.
