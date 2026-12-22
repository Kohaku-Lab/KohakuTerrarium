"""Every ``kt`` command line in the documentation is one the parser accepts."""

from pathlib import Path

import pytest

from tests.unit.cli.documented.grammar import problem
from tests.unit.cli.documented.reading import ROOT, commands, documents, exempted


def _problems(path: Path, text: str) -> list[str]:
    markers = exempted(path, text)
    used = set()
    found = []
    for command in commands(path, text):
        reason = problem(command.program, command.text, complete=command.complete)
        if not reason:
            continue
        lines = range(command.line, command.last_line + 1)
        covering = {at for at, exempt in markers if set(exempt) & set(lines)}
        used |= covering
        if not covering:
            found.append(f"{command}\n    {reason}")
    for at, _ in markers:
        if at not in used:
            where = path.relative_to(ROOT).as_posix()
            found.append(f"{where}:{at}: skip marker exempts no wrong command")
    return found


def test_documented_command_lines_match_the_parser():
    found = []
    seen = 0
    for path in documents():
        text = path.read_text(encoding="utf-8")
        seen += sum(1 for _ in commands(path, text))
        found += _problems(path, text)
    assert seen > 1500
    assert not found, "\n" + "\n".join(found)


def _check(text: str, name: str = "docs/page.md") -> list[str]:
    return [line.splitlines()[-1].strip() for line in _problems(ROOT / name, text)]


@pytest.mark.parametrize(
    "line",
    [
        "kt run @pkg/creatures/swe --mode tui",
        "kt run @pkg/creatures/swe --task-file task.md > out.md 2>&1",
        "KT_CONFIG_DIR=/x sudo kt serve start --port 9000 && echo --nope",
        "/usr/local/bin/kt serve status   # --nope",
        "python -m kohakuterrarium serve stop --timeout 3",
        "kt drive --session <id> [--json] {list | show | create}",
        "kt memory rebuild s [--vectors auto|drop|rebuild] [--provider ...]",
        "kt-ui resume --last --inline",
        "kt tui @pkg/creatures/swe --add @pkg/creatures/critic",
        "# a note about what kt terrarium was",
        "cat session.kt terrarium",
    ],
)
def test_accepts(line):
    assert _check(f"```bash\n{line}\n```") == []


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("kt terrarium run x.yaml", "invalid choice: 'terrarium'"),
        ("kt terrarium run <path> [flags]", "kt has no command 'terrarium'"),
        ("# kt terrarium run x.yaml", "invalid choice: 'terrarium'"),
        ("echo a | kt terrarium run x.yaml", "invalid choice: 'terrarium'"),
        ("kt run x --mode tui \\\n  --seed hello", "arguments: --seed"),
        ("kt run <path> --seed hello", "kt run has no --seed"),
        ("kt run <path> --mode web", "--mode does not take 'web'"),
        ("kt serve --mode lab-host", "invalid choice: 'lab-host'"),
        ("kt model default", "arguments are required: name"),
        ("kt-ui x --mode tui", "arguments: --mode"),
        ("kt ui resume --daemon", "arguments: --daemon"),
    ],
)
def test_refuses(line, reason):
    (found,) = _check(f"```bash\n{line}\n```")
    assert reason in found


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Use `kt terrarium info` here.", "kt has no command 'terrarium'"),
        ("Wrapped `kt serve --mode\nlab-host` span.", "kt serve has no --mode"),
        ("| `kt serve start/pause` | x |", "kt serve has no command 'pause'"),
        ("`kt serve logs --follow --level`", "kt serve logs has no --level"),
        ("`kt run --verbose`", "kt run has no --verbose"),
    ],
)
def test_refuses_inline_code(text, reason):
    (found,) = _check(text)
    assert reason in found


def test_inline_code_may_leave_arguments_out():
    assert _check("`kt model default`, `kt mcp list`, `kt search --mode -k`") == []


def test_reads_comments_of_example_files():
    (found,) = _check(
        "# Run:\n#   kt terrarium run x\nname: a\n", "examples/a/config.yaml"
    )
    assert "invalid choice: 'terrarium'" in found
    assert _check("# all of it goes into the kt log here\n", "examples/a.yaml") == []


class TestSkipMarker:
    BAD = "`kt terrarium run`"

    def test_exempts_its_own_line_only(self):
        text = f"{self.BAD} <!-- kt-docs: skip -->\n\n{self.BAD}\n"
        assert len(_check(text)) == 1

    def test_alone_exempts_the_next_line_only(self):
        text = f"<!-- kt-docs: skip: removed in 1.4 -->\n{self.BAD}\n{self.BAD}\n"
        assert len(_check(text)) == 1

    def test_exempts_the_code_block_that_follows(self):
        block = "```bash\nkt terrarium run a\nkt terrarium run b\n```\n"
        assert _check(f"<!-- kt-docs: skip -->\n{block}") == []
        assert len(_check(f"<!-- kt-docs: skip -->\n{block}\n{block}")) == 2

    def test_is_refused_where_nothing_needs_it(self):
        assert _check("`kt run x` <!-- kt-docs: skip -->") == [
            "docs/page.md:1: skip marker exempts no wrong command"
        ]
