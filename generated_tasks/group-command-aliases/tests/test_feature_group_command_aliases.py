import click


def test_invoke_subcommand_via_alias(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["co", "chk"])
    @click.argument("branch")
    def checkout(branch):
        click.echo(f"checked out {branch}")

    for name in ("checkout", "co", "chk"):
        res = runner.invoke(cli, [name, "main"])
        assert res.exit_code == 0
        assert res.output.strip() == "checked out main"


def test_unknown_alias_fails(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["ls"])
    def list_items():
        click.echo("ok")

    res = runner.invoke(cli, ["unknown"])
    assert res.exit_code == 2


def test_help_displays_aliases(runner):
    @click.group()
    def cli():
        pass

    @cli.command(aliases=["rm", "del"], help="Remove item.")
    def delete():
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "(aliases: rm, del)" in res.output
