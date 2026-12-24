import { afterEach, describe, expect, it } from "vitest"

import { focusAgain } from "@/platform/desktop/vscode/focusAgain"

const pageFocused = () => window.dispatchEvent(new Event("focus"))

function field() {
  const box = document.body.appendChild(document.createElement("textarea"))
  box.focus()
  focusAgain(() => box.focus())
  return box
}

afterEach(() => document.body.replaceChildren())

describe("the field a command of VS Code goes to", () => {
  it("has the cursor again after VS Code has focused the page", () => {
    const box = field()
    box.blur()
    pageFocused()
    expect(document.activeElement).toBe(box)
  })

  it.each(["pointerdown", "keydown"])("leaves the cursor alone after a %s of the user", (type) => {
    const box = field()
    window.dispatchEvent(new Event(type))
    box.blur()
    pageFocused()
    expect(document.activeElement).toBe(document.body)
  })

  it("takes the cursor from no other field", () => {
    field()
    const other = document.body.appendChild(document.createElement("input"))
    other.focus()
    pageFocused()
    expect(document.activeElement).toBe(other)
  })
})
