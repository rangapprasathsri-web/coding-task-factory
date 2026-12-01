# Feature: Structured JSON Command Schema Export

## Overview
Add a `to_schema_dict(self, ctx: Context | None = None) -> dict[str, Any]` method to `click.Command` and `click.Group` for structured, JSON-serializable CLI introspection.

## Requirements
1. `Command.to_schema_dict(self, ctx: Context | None = None) -> dict[str, Any]`:
   - If `ctx` is `None`, create a `Context(self, info_name=self.name)`.
   - Return a JSON-serializable `dict` with keys:
     - `"name"`: `self.name`
     - `"help"`: `self.help`
     - `"short_help"`: `self.get_short_help_str()`
     - `"hidden"`: `self.hidden`
     - `"deprecated"`: `self.deprecated`
     - `"params"`: list of dicts for each parameter in `self.get_params(ctx)`, each containing:
       - `"name"`: `param.name`
       - `"param_type"`: `param.param_type_name`
       - `"type"`: `param.type.name`
       - `"required"`: `param.required`
       - `"multiple"`: `param.multiple`
       - `"opts"`: `list(param.opts)`
       - `"default"`: `None` if `param.default is UNSET` or `callable(param.default)`, else `param.default`
       - `"help"`: `getattr(param, "help", None)`
2. `Group.to_schema_dict(self, ctx: Context | None = None) -> dict[str, Any]`:
   - Create `Context(self, info_name=self.name)` if `ctx` is `None`.
   - Call `super().to_schema_dict(ctx)` and add `"commands"`: a dict mapping each subcommand name from `self.list_commands(ctx)` to `cmd.to_schema_dict(ctx._make_sub_context(cmd))`.
3. Standard `--help` formatting and `to_info_dict` must remain completely unchanged.
