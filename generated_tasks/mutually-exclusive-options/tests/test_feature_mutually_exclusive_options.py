import click


def test_mutually_exclusive_raises_usage_error(runner):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True, mutually_exclusive=["as_json"])
    def cli(as_json, as_yaml):
        click.echo(f"{as_json}:{as_yaml}")

    res = runner.invoke(cli, ["--json", "--yaml"])
    assert res.exit_code == 2
    assert "cannot be used together with" in res.output


def test_mutually_exclusive_allows_single_option(runner):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["as_yaml"])
    @click.option("--yaml", "as_yaml", is_flag=True, mutually_exclusive=["as_json"])
    def cli(as_json, as_yaml):
        click.echo(f"{as_json}:{as_yaml}")

    res = runner.invoke(cli, ["--json"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:False"


def test_mutually_exclusive_ignores_defaults_and_env(runner, monkeypatch):
    @click.command()
    @click.option("--json", "as_json", is_flag=True, mutually_exclusive=["mode"])
    @click.option("--mode", default="text", envvar="CLI_MODE")
    def cli(as_json, mode):
        click.echo(f"{as_json}:{mode}")

    monkeypatch.setenv("CLI_MODE", "fast")
    res = runner.invoke(cli, ["--json"])
    assert res.exit_code == 0
    assert res.output.strip() == "True:fast"


def test_mutually_exclusive_attribute_stored():
    opt = click.Option(["--alpha"], mutually_exclusive=["beta", "gamma"])
    assert opt.mutually_exclusive == ("beta", "gamma")
