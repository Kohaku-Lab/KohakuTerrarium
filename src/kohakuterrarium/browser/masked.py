"""Which fields of a page show dots in place of what was typed."""

# `masked(field)`: of the type password, or a text that the page itself draws as dots.
MASKED_JS = """
  const masked = (one) => {
    if (one.tagName !== "INPUT") return false
    if (one.type === "password") return true
    const drawn = getComputedStyle(one).webkitTextSecurity
    return !!drawn && drawn !== "none"
  }
"""

__all__ = ["MASKED_JS"]
