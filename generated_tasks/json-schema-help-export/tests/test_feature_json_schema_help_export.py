import json
import click


def test_command_to_schema_dict_json_serializable():
    @click.command(name="greet", help="Greet a user.")
    @click.option("--count", default=1, type=int, help="Repeat count.")
    @click.argument("name", required=True)
    def greet(count, name):
        pass

    schema = greet.to_schema_dict()
    dumped = json.dumps(schema)
    parsed = json.loads(dumped)

    assert parsed["name"] == "greet"
    assert parsed["help"] == "Greet a user."
    names = {p["name"]: p for p in parsed["params"]}
    assert "count" in names
    assert names["count"]["default"] == 1
    assert names["count"]["param_type"] == "option"
    assert "name" in names
    assert names["name"]["required"] is True


def test_group_to_schema_dict_includes_subcommands():
    @click.group(name="root")
    def root():
        pass

    @root.command(name="build", help="Build project.")
    @click.option("--release", is_flag=True)
    def build(release):
        pass

    schema = root.to_schema_dict()
    assert "commands" in schema
    assert "build" in schema["commands"]
    assert schema["commands"]["build"]["help"] == "Build project."


def test_default_help_unchanged(runner):
    @click.command()
    @click.option("--flag", is_flag=True, help="A flag.")
    def cli(flag):
        pass

    res = runner.invoke(cli, ["--help"])
    assert res.exit_code == 0
    assert "--flag" in res.output
