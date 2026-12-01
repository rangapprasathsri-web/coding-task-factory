import click
from click.core import ParameterSource


def test_flat_envvar_prefix_on_subcommand(runner, monkeypatch):
    @click.group()
    def cli():
        pass

    @cli.command()
    @click.option("--token", default="none")
    @click.pass_context
    def deploy(ctx, token):
        src = ctx.get_parameter_source("token")
        click.echo(f"{token}:{src.name}")

    monkeypatch.setenv("MY_APP_TOKEN", "secret123")
    res = runner.invoke(cli, ["deploy"], envvar_prefix="my-app")
    assert res.exit_code == 0
    assert res.output.strip() == "secret123:ENVIRONMENT"


def test_cli_overrides_envvar_prefix(runner, monkeypatch):
    @click.command(context_settings={"envvar_prefix": "TOOL"})
    @click.option("--port", default=8000, type=int)
    def serve(port):
        click.echo(str(port))

    monkeypatch.setenv("TOOL_PORT", "9000")
    res_env = runner.invoke(serve, [])
    assert res_env.exit_code == 0
    assert res_env.output.strip() == "9000"

    res_cli = runner.invoke(serve, ["--port", "7070"])
    assert res_cli.exit_code == 0
    assert res_cli.output.strip() == "7070"


def test_allow_from_autoenv_false_skips_envvar_prefix(runner, monkeypatch):
    @click.command(context_settings={"envvar_prefix": "TOOL"})
    @click.option("--secret", default="fallback", allow_from_autoenv=False)
    def cmd(secret):
        click.echo(secret)

    monkeypatch.setenv("TOOL_SECRET", "leaked")
    res = runner.invoke(cmd, [])
    assert res.exit_code == 0
    assert res.output.strip() == "fallback"
