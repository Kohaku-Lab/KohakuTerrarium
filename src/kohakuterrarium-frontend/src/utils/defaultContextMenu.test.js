import { describe, it, expect, beforeEach, afterEach, vi } from "vitest"

import { installDefaultContextMenuGuard } from "./defaultContextMenu"

function contextMenuOn(target) {
  const event = new window.MouseEvent("contextmenu", { bubbles: true, cancelable: true })
  target.dispatchEvent(event)
  return event
}

describe("installDefaultContextMenuGuard", () => {
  let uninstall

  beforeEach(() => {
    uninstall = installDefaultContextMenuGuard()
  })

  afterEach(() => {
    uninstall()
    uninstall = undefined
    document.body.innerHTML = ""
    delete window.__TAURI_INTERNALS__
    delete window.pywebview
    window.getSelection()?.removeAllRanges()
  })

  it("leaves the menu alone in a plain browser", () => {
    document.body.innerHTML = "<div id='plain'>x</div>"

    expect(contextMenuOn(document.getElementById("plain")).defaultPrevented).toBe(false)
  })

  it("leaves the menu alone in the pywebview shell", () => {
    window.pywebview = { api: {} }
    document.body.innerHTML = "<div id='plain'>x</div>"

    expect(contextMenuOn(document.getElementById("plain")).defaultPrevented).toBe(false)
  })

  it("suppresses the stock menu on ordinary elements in the Tauri shell", () => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = "<div id='plain'>x</div>"

    expect(contextMenuOn(document.getElementById("plain")).defaultPrevented).toBe(true)
  })

  it.each([
    ["an input", "<input id='field' />"],
    ["a textarea", "<textarea id='field'></textarea>"],
    [
      "a contenteditable host",
      "<div id='host' contenteditable='true'><span id='field'>x</span></div>",
    ],
  ])("keeps the native menu on editable targets (%s)", (_name, html) => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = html

    expect(contextMenuOn(document.getElementById("field")).defaultPrevented).toBe(false)
  })

  it("suppresses the native menu on a contenteditable=false element", () => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = "<div id='disabled' contenteditable='false'>x</div>"

    expect(contextMenuOn(document.getElementById("disabled")).defaultPrevented).toBe(true)
  })

  it("keeps the native menu while text is selected, suppresses otherwise", () => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = "<div id='text'>selected words</div>"
    const text = document.getElementById("text")

    const range = document.createRange()
    range.selectNodeContents(text)
    const selection = window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(range)

    expect(contextMenuOn(text).defaultPrevented).toBe(false)

    selection?.removeAllRanges()

    expect(contextMenuOn(text).defaultPrevented).toBe(true)
  })

  it("leaves events the page already handled alone", () => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = "<div id='handled'>x</div>"
    const handled = document.getElementById("handled")
    const pageMenu = new window.MouseEvent("contextmenu", { bubbles: true, cancelable: true })
    const preventDefault = vi.spyOn(pageMenu, "preventDefault")
    handled.addEventListener("contextmenu", (event) => event.preventDefault())
    handled.dispatchEvent(pageMenu)

    expect(pageMenu.defaultPrevented).toBe(true)
    expect(preventDefault).toHaveBeenCalledTimes(1)

    handled.remove()
  })

  it("stops intercepting once uninstalled", () => {
    window.__TAURI_INTERNALS__ = { invoke: () => {} }
    document.body.innerHTML = "<div id='plain'>x</div>"
    uninstall()

    expect(contextMenuOn(document.getElementById("plain")).defaultPrevented).toBe(false)
  })
})
