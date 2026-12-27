"""Which commands run without a question: a wrong yes changes files behind the user's back."""

import pytest

from kohakuterrarium.builtins.tools.bash.reading import only_reads


@pytest.mark.parametrize(
    "command",
    [
        "ls -l --time-style=long-iso",
        'cat "a b.md" && ls -la | head -5',
        "grep -rn --include=*.py 'a|b' src 2>/dev/null",
        'cd D:/x && find . -maxdepth 2 -name "*.md" | sort -n',
        "ls *.md 2>&1; pwd\nwc -l a",
        "cat 'D:\\notes\\a.md' \"D:\\notes\\b.md\"",
    ],
)
def test_a_command_that_lists_or_reads(command):
    assert only_reads(command)
    assert not only_reads(command, "pwsh")


@pytest.mark.parametrize(
    "command",
    [
        "",
        "ls > names.txt",
        "cat a>b",
        "ls 2>/dev/nullx",
        "ls; rm a",
        "ls & rm a",
        "ls | xargs rm",
        "ls || ./clean",
        "cat $(rm a)",
        'echo "$(rm a)"',
        "ls `rm a`",
        "cat <(rm a)",
        "LS_COLORS=x ls",
        "PAGER=./x git log",
        "find . -delete",
        "find . -exec rm {} +",
        "find * -name x",
        "sort -o a b",
        "sort --compress-program=./x a",
        "tree -o a",
        "cat a \\\nb",
        'ls "a\\" ; rm a #"',
        "ls 'a",
        "cat //host/share/a",
        "grep -f//host/share/a b",
        "cat '\\\\host\\share\\a'",
        "sed -i s/a/b/ c",
        "git status",
    ],
)
def test_what_may_change_or_start_something(command):
    assert not only_reads(command)
