# Feature: Mutually Exclusive Option Groups

## Overview
Add support for declaring mutually exclusive options on `click.Option` (and `@click.option(...)`).

## Requirements
1. `click.Option.__init__` must accept an optional keyword argument `mutually_exclusive: Sequence[str] = ()` and store it as `self.mutually_exclusive: tuple[str, ...] = tuple(mutually_exclusive)`.
2. During `Command.parse_args(ctx, args)`, after all parameters have been parsed and processed, validate `mutually_exclusive` constraints for every `Option` on the command:
   - An option participates in the conflict check only when its `ParameterSource` in `ctx` is `ParameterSource.COMMANDLINE`.
   - If an option `opt` was provided on the command line and any parameter name `other_name` listed in `opt.mutually_exclusive` also has `ctx.get_parameter_source(other_name) == ParameterSource.COMMANDLINE`, raise `click.UsageError` with `ctx=ctx` and the deterministic message:
     `f"Illegal usage: option '{opt.name}' cannot be used together with '{other_name}'."`
3. Options supplied only via defaults or environment variables must not trigger a command-line mutual-exclusion error.
4. Existing `click.Option` and `Command.parse_args` behavior when `mutually_exclusive` is empty must remain unchanged.
