import { afterEach, describe, expect, it, vi } from "vitest"

import { copyText } from "./clipboard.js"

/** Install `execCommand("copy")` that records what was selected; returns the log. */
function installCommand(result = true) {
  const copied = []
  document.execCommand = vi.fn((name) => {
    const el = document.activeElement
    if (name === "copy" && el?.tagName === "TEXTAREA") {
      copied.push({
        text: el.value.slice(el.selectionStart, el.selectionEnd),
        dialog: !!el.closest('[role="dialog"]'),
      })
    }
    return result
  })
  return copied
}

const clipboard = (value) => vi.stubGlobal("navigator", { clipboard: value })

afterEach(() => {
  vi.unstubAllGlobals()
  delete document.execCommand
  document.body.innerHTML = ""
})

describe("copyText", () => {
  it("uses the clipboard API where the browser offers it", async () => {
    const writeText = vi.fn(async () => {})
    clipboard({ writeText })
    const copied = installCommand()
    await copyText("hello")
    expect(writeText).toHaveBeenCalledWith("hello")
    expect(copied).toEqual([])
  })

  it("copies on a plain-HTTP address, where there is no clipboard API", async () => {
    clipboard(undefined)
    const copied = installCommand()
    await copyText("line one\nline two")
    expect(copied).toEqual([{ text: "line one\nline two", dialog: false }])
    expect(document.querySelector("textarea")).toBeNull()
  })

  it("falls back when the clipboard API refuses", async () => {
    clipboard({ writeText: vi.fn().mockRejectedValue(new Error("denied")) })
    const copied = installCommand()
    await copyText("x")
    expect(copied).toEqual([{ text: "x", dialog: false }])
  })

  it("stays inside an open dialog and gives focus back", async () => {
    clipboard(undefined)
    document.body.innerHTML = '<div role="dialog"><button>Copy</button></div>'
    const button = document.querySelector("button")
    button.focus()
    const copied = installCommand()
    await copyText("x")
    expect(copied).toEqual([{ text: "x", dialog: true }])
    expect(document.activeElement).toBe(button)
  })

  it("starts within the click while the text is still on its way", async () => {
    const written = []
    vi.stubGlobal(
      "ClipboardItem",
      class {
        constructor(types) {
          this.types = types
        }
      },
    )
    clipboard({ write: async ([item]) => void written.push(item.types["text/plain"]) })
    let arrive
    const copying = copyText(new Promise((resolve) => (arrive = resolve)))
    expect(written).toHaveLength(1)
    arrive("the whole page")
    await copying
    expect(await (await written[0]).text()).toBe("the whole page")
  })

  it("throws when nothing could be copied", async () => {
    clipboard(undefined)
    await expect(copyText("x")).rejects.toThrow()
    installCommand(false)
    await expect(copyText("x")).rejects.toThrow()
  })
})
