"""Short LaTeX formulas as one line of Unicode.

``one_line`` gives None for what one line cannot say (matrices, cases, an unknown command):
the source is shown then.
"""

import re

_SYMBOLS = {
    name: symbol
    for pairs in (
        "alpha α beta β gamma γ delta δ epsilon ε varepsilon ε zeta ζ eta η theta θ iota ι",
        "kappa κ lambda λ mu μ nu ν xi ξ pi π rho ρ sigma σ tau τ upsilon υ phi φ varphi φ",
        "chi χ psi ψ omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ Phi Φ Psi Ψ",
        "Omega Ω int ∫ iint ∬ oint ∮ sum ∑ prod ∏ partial ∂ nabla ∇ infty ∞ pm ± mp ∓",
        "times × div ÷ cdot · ast ∗ circ ∘ oplus ⊕ otimes ⊗ leq ≤ le ≤ geq ≥ ge ≥ neq ≠ ne ≠",
        "approx ≈ equiv ≡ sim ∼ propto ∝ ll ≪ gg ≫ in ∈ notin ∉ ni ∋ subset ⊂ subseteq ⊆",
        "supset ⊃ supseteq ⊇ cup ∪ cap ∩ setminus ∖ emptyset ∅ varnothing ∅ forall ∀ exists ∃",
        "neg ¬ lnot ¬ land ∧ wedge ∧ lor ∨ vee ∨ to → rightarrow → leftarrow ← gets ←",
        "Rightarrow ⇒ implies ⇒ Leftarrow ⇐ iff ⇔ Leftrightarrow ⇔ leftrightarrow ↔ mapsto ↦",
        "ldots … dots … cdots ⋯ vdots ⋮ prime ′ degree ° angle ∠ perp ⊥ parallel ∥ mid ∣",
        "langle ⟨ rangle ⟩ lceil ⌈ rceil ⌉ lfloor ⌊ rfloor ⌋ hbar ℏ ell ℓ Re ℜ Im ℑ aleph ℵ",
    )
    for name, symbol in zip(pairs.split()[::2], pairs.split()[1::2])
}
_WORDS = frozenset(
    "sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan log ln lg exp lim max min "
    "sup inf det dim ker gcd arg Pr".split()
)
# a space that is meant to be a wide one
_WIDE = "\u2003"
_SPACES = {
    ",": " ",
    ";": " ",
    ":": " ",
    "!": "",
    " ": " ",
    "quad": _WIDE,
    "qquad": _WIDE * 2,
}
_ESCAPED = "{}%$#&_|"
_PLAIN_ARGUMENT = frozenset(
    "text textbf textit mathrm mathbf mathit mathsf operatorname".split()
)
# commands that only change how large something is
_SIZES = frozenset(
    "left right big Big bigg Bigg displaystyle textstyle limits nolimits".split()
)
_ACCENTS = {
    "hat": "\u0302",
    "bar": "\u0304",
    "tilde": "\u0303",
    "vec": "\u20d7",
    "dot": "\u0307",
}
_BOARD = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "P": "ℙ", "E": "𝔼"}
_VULGAR = {
    ("1", "2"): "½", ("1", "3"): "⅓", ("2", "3"): "⅔", ("1", "4"): "¼", ("3", "4"): "¾",
    ("1", "5"): "⅕", ("2", "5"): "⅖", ("3", "5"): "⅗", ("4", "5"): "⅘", ("1", "6"): "⅙",
    ("5", "6"): "⅚", ("1", "8"): "⅛", ("3", "8"): "⅜", ("5", "8"): "⅝", ("7", "8"): "⅞",
}  # fmt: skip
_RAISED = str.maketrans(
    "0123456789+-−=()abcdefghijklmnoprstuvwxyzABDEGHIJKLMNOPRTUVW′",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ′",
)
_LOWERED = str.maketrans(
    "0123456789+-−=()aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"
)
_TOKEN = re.compile(r"\\[A-Za-z]+|\\.|[{}^_]|\s+|.", re.DOTALL)


class _Unknown(Exception):
    """Something one line of text cannot say."""


class _Reader:
    def __init__(self, source: str):
        self.tokens = _TOKEN.findall(source)
        self.at = 0

    def rest(self, closing: str = "") -> str:
        """Everything up to ``closing`` (the end of a group), or to the end."""
        out = ""
        while self.at < len(self.tokens):
            if self.tokens[self.at] == closing:
                self.at += 1
                return out
            out += self.piece()
        if closing:
            raise _Unknown
        return out

    def piece(self) -> str:
        token = self.tokens[self.at]
        self.at += 1
        if token.isspace():
            return " "
        if token == "{":
            return self.rest("}")
        if token in "^_":
            return self._script(token)
        if token in "}&" or token == "\\\\":
            raise _Unknown
        if token.startswith("\\"):
            return self._command(token[1:])
        return "−" if token == "-" else token

    def argument(self) -> str:
        while self.at < len(self.tokens) and self.tokens[self.at].isspace():
            self.at += 1
        if self.at >= len(self.tokens):
            raise _Unknown
        return self.piece().strip()

    def _script(self, mark: str) -> str:
        body = self.argument()
        table = _RAISED if mark == "^" else _LOWERED
        packed = body.replace(" ", "")
        if all(ord(c) in table for c in packed):
            return packed.translate(table)
        if body == "∘" and mark == "^":
            return "°"
        return f"{mark}{body}" if len(body) == 1 else f"{mark}({body})"

    def _command(self, name: str) -> str:
        if name in _SYMBOLS:
            return _SYMBOLS[name]
        if name in _WORDS:
            # a word of its own: sin x, but sin(x)
            following = self.tokens[self.at] if self.at < len(self.tokens) else ""
            return name + (
                " " if following[:1].isalnum() or following[:1] == "\\" else ""
            )
        if name in _SPACES:
            return _SPACES[name]
        if name in _SIZES:
            return ""
        if name in _PLAIN_ARGUMENT:
            return self._verbatim()
        if name in _ESCAPED:
            return name
        if name in ("frac", "tfrac", "dfrac"):
            above, below = self.argument(), self.argument()
            return _VULGAR.get((above, below)) or f"{_held(above)}/{_held(below)}"
        if name == "sqrt":
            degree = ""
            if self.at < len(self.tokens) and self.tokens[self.at] == "[":
                self.at += 1
                degree = self.rest("]").translate(_RAISED)
            return f"{degree}√{_held(self.argument())}"
        if name in _ACCENTS:
            body = self.argument()
            if len(body) == 1:
                return body + _ACCENTS[name]
        if name == "mathbb":
            body = self.argument()
            if body in _BOARD:
                return _BOARD[body]
        raise _Unknown

    def _verbatim(self) -> str:
        """The text of ``\\text{…}``, its spaces kept."""
        if self.at >= len(self.tokens) or self.tokens[self.at] != "{":
            raise _Unknown
        end = self.tokens.index("}", self.at) if "}" in self.tokens[self.at :] else -1
        if end < 0:
            raise _Unknown
        body = "".join(self.tokens[self.at + 1 : end])
        self.at = end + 1
        return body


def _held(part: str) -> str:
    """``part`` in brackets where it would not hold together beside another sign."""
    return part if len(part) == 1 or re.fullmatch(r"[\w.]+", part) else f"({part})"


def one_line(source: str) -> str | None:
    try:
        shown = _Reader(source.strip()).rest()
    except (_Unknown, RecursionError):
        return None
    return re.sub(r" {2,}", " ", shown).replace(_WIDE, "  ").strip() or None


__all__ = ["one_line"]
