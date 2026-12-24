"""What the field that has the keyboard needs beside the picture of the page.

The list of a ``select`` is drawn outside the page, so no picture has it; the user
picks from the choices beside the picture instead.
"""

from typing import Any

MAX_CHOICES = 500
MAX_CHOICE_CHARS = 200

_DEEP = """
  let at = document.activeElement
  while (at && at.shadowRoot && at.shadowRoot.activeElement) at = at.shadowRoot.activeElement
"""
FOCUS_JS = "() => {" + _DEEP + f"""
  if (!at) return null
  if (at.tagName === "INPUT" && at.type === "password") return {{ kind: "password" }}
  if (at.tagName !== "SELECT" || at.multiple || at.size > 1 || at.disabled) return null
  const choices = [...at.options].slice(0, {MAX_CHOICES})
  return {{
    kind: "select",
    index: at.selectedIndex,
    choices: choices.map((one) => one.label.slice(0, {MAX_CHOICE_CHARS})),
  }}
}}"""
_CHOOSE_JS = """
  if (!at || at.tagName !== "SELECT" || !at.options[INDEX]) return false
  at.selectedIndex = INDEX
  at.dispatchEvent(new Event("input", { bubbles: true, composed: true }))
  at.dispatchEvent(new Event("change", { bubbles: true }))
  return true
}"""


def choose_js(index: int) -> str:
    """Take the option at ``index`` of the ``select`` that has the keyboard."""
    return "() => {" + _DEEP + _CHOOSE_JS.replace("INDEX", str(int(index)))


def focused(results: list[Any]) -> dict[str, Any] | None:
    """The first field of the page's frames that needs something, checked."""
    for found in results:
        if not isinstance(found, dict):
            continue
        if found.get("kind") == "password":
            return {"kind": "password"}
        choices, index = found.get("choices"), found.get("index")
        if isinstance(choices, list) and type(index) is int:
            named = [str(one) for one in choices[:MAX_CHOICES]]
            return {"kind": "select", "choices": named, "index": index}
    return None
