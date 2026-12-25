"""Mermaid flowcharts and LaTeX read into text, or left to their source."""

import pytest

from kohakuterrarium.terminal.ktui.ui.notation import flowchart
from kohakuterrarium.terminal.ktui.ui.notation import latex


def _lines(source: str) -> list[str]:
    chart = flowchart.read(source)
    assert chart is not None, source
    return ["".join(run["text"] for run in line) for line in flowchart.draw(chart)]


class TestFlowchart:
    def test_one_way_on_is_a_line_and_a_choice_a_branch_each(self):
        source = """graph LR
          A[Client] --> B(Gateway) %% a comment
          B --> C{"token (left)?"}
          C -->|yes| D[[Service]]
          C -- no --> E((429))
          style A fill:#fff"""
        assert _lines(source) == [
            "Client ─→ Gateway ─→ token (left)?",
            "                     ├─ yes ─→ Service",
            "                     ╰─ no ─→ 429",
        ]

    def test_every_way_to_write_an_edge(self):
        chart = flowchart.read(
            "flowchart TD\n a-b-->c; c-.->d\n c ==> e & f\n _x --- g:::big\n d -. t .-> g"
        )
        assert chart.edges == [
            ("a-b", "c", ""),
            ("c", "d", ""),
            ("c", "e", ""),
            ("c", "f", ""),
            ("_x", "g", ""),
            ("d", "g", "t"),
        ]

    def test_too_wide_stands_below_each_other(self):
        names = [f"a rather long step {i}" for i in range(4)]
        edges = " --> ".join(f"n{i}[{name}]" for i, name in enumerate(names))
        lines = _lines(f"graph LR\n{edges}")
        assert lines[0] == names[0] and lines[1] == f"╰─→ {names[1]}"
        assert len(lines) == 4

    @pytest.mark.parametrize(
        "source",
        [
            "graph LR\n A --> B --> A",
            "graph LR\n" + "\n".join(f"n{i} --> n{i + 1}" for i in range(12)),
        ],
        ids=["it goes round", "many nodes"],
    )
    def test_what_has_no_picture_lists_its_edges(self, source):
        chart = flowchart.read(source)
        lines = _lines(source)
        assert len(lines) == len(chart.edges)
        assert all(" → " in line for line in lines)

    @pytest.mark.parametrize(
        "source",
        [
            "",
            "sequenceDiagram\n A->>B: hi",
            "graph LR\n subgraph one\n A --> B\n end",
            "graph LR\n A[never closed --> B",
            "graph LR\n A -->",
        ],
    )
    def test_what_it_does_not_understand_is_not_drawn_in_part(self, source):
        assert flowchart.read(source) is None


class TestLatex:
    @pytest.mark.parametrize(
        ("source", "shown"),
        [
            (r"\int_0^1 x^2\,dx = \frac{1}{3}", "∫₀¹ x² dx = ⅓"),
            (r"x^{n + 1}", "xⁿ⁺¹"),
            (r"\frac{a+b}{2}", "(a+b)/2"),
            (r"\sqrt[3]{x+1} \leq \sin x", "³√(x+1) ≤ sin x"),
            (r"e^{i\pi}", "e^(iπ)"),
            (r"\text{rate of } \alpha - 1", "rate of α − 1"),
            (r"f: \mathbb{R} \to \mathbb{R}", "f: ℝ → ℝ"),
        ],
    )
    def test_a_short_formula_is_one_line(self, source, shown):
        assert latex.one_line(source) == shown

    @pytest.mark.parametrize(
        "source",
        [
            r"\begin{matrix} a & b \\ c & d \end{matrix}",
            r"\unknown{x}",
            r"\frac{1}",
            "{x",
            "x}",
            "{" * 5000 + "}" * 5000,
            "",
        ],
    )
    def test_what_one_line_cannot_say_is_left_to_the_source(self, source):
        assert latex.one_line(source) is None
