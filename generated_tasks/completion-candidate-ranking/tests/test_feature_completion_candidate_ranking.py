import click
from click.shell_completion import CompletionItem, ShellComplete


def test_completion_item_priority_default_and_custom():
    default_item = CompletionItem("alpha")
    assert default_item.priority == 0
    high_item = CompletionItem("beta", priority=10)
    assert high_item.priority == 10


def test_get_completions_ranks_by_priority_and_prefix():
    def custom_complete(ctx, param, incomplete):
        return [
            CompletionItem("zebra", priority=1),
            CompletionItem("apple", priority=10),
            CompletionItem("avocado", priority=5),
            CompletionItem("apricot", priority=5),
        ]

    @click.command()
    @click.option("--fruit", shell_complete=custom_complete)
    def cli(fruit):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    results = comp.get_completions(["--fruit"], "ap")
    assert [r.value for r in results] == ["apple", "apricot", "avocado", "zebra"]


def test_get_completions_sorts_by_priority_when_incomplete_empty():
    def custom_complete(ctx, param, incomplete):
        return [
            CompletionItem("low", priority=1),
            CompletionItem("high", priority=10),
        ]

    @click.command()
    @click.option("--item", shell_complete=custom_complete)
    def cli(item):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    results = comp.get_completions(["--item"], "")
    assert [r.value for r in results] == ["high", "low"]


def test_get_completions_prefix_before_non_prefix_at_equal_priority():
    def custom_complete(ctx, param, incomplete):
        return [
            CompletionItem("x_alpha"),
            CompletionItem("alpha_x"),
            CompletionItem("alpha_a"),
        ]

    @click.command()
    @click.option("--item", shell_complete=custom_complete)
    def cli(item):
        pass

    comp = ShellComplete(cli, {}, "cli", "_CLI_COMPLETE")
    results = comp.get_completions(["--item"], "alpha")
    assert [r.value for r in results] == ["alpha_x", "alpha_a", "x_alpha"]
