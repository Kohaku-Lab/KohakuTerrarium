import { afterEach, describe, expect, it, vi } from "vitest"

import { openLayer } from "@/platform/keyboard/focus/layers"

const releases = []

function add(html) {
  const el = document.createElement("div")
  el.innerHTML = html
  el.checkVisibility = () => true
  el.getClientRects = () => [{}]
  document.body.append(el)
  for (const one of el.querySelectorAll("*")) {
    one.checkVisibility = () => true
    one.getClientRects = () => [{}]
  }
  return el
}
async function open(el, options) {
  const release = openLayer({ el, ...options })
  releases.push(release)
  await Promise.resolve()
  return release
}
function press(key, options = {}) {
  const event = new KeyboardEvent("keydown", { key, bubbles: true, cancelable: true, ...options })
  document.activeElement.dispatchEvent(event)
}

afterEach(() => {
  releases.splice(0).forEach((release) => release())
  document.body.innerHTML = ""
})

describe("what lies over the page", () => {
  it("closes only the topmost by Escape and gives the focus back step by step", async () => {
    const opener = add("<button>open</button>").firstChild
    opener.focus()
    const dialog = add("<button>menu</button><button>ok</button>")
    const closeDialog = vi.fn()
    const page = vi.fn()
    window.addEventListener("keydown", page)
    const leaveDialog = await open(dialog, { close: closeDialog })
    dialog.firstChild.focus()

    const menu = add("<button>a</button><button>b</button>")
    const leaveMenu = await open(menu, { close: () => leaveMenu(), menu: true })
    expect(document.activeElement).toBe(menu.firstChild)
    press("Escape")
    expect(document.activeElement).toBe(dialog.firstChild)
    expect(closeDialog).not.toHaveBeenCalled()
    press("Escape")
    expect(closeDialog).toHaveBeenCalledOnce()
    expect(page).not.toHaveBeenCalled()
    leaveDialog()
    expect(document.activeElement).toBe(opener)
    window.removeEventListener("keydown", page)
  })

  it("leaves the focus where the user put it since", async () => {
    const opener = add("<button>open</button>").firstChild
    const elsewhere = add("<button>else</button>").firstChild
    opener.focus()
    const leave = await open(add("<button>ok</button>"), { close: () => {} })
    elsewhere.focus()
    leave()
    expect(document.activeElement).toBe(elsewhere)
  })

  it("keeps the page out of reach until the last dialog over it is gone, whichever goes first", async () => {
    const page = add("<button>page</button>")
    const first = add('<div aria-modal="true"><button>one</button></div>')
    const leaveFirst = await open(first)
    const second = add('<div aria-modal="true"><button>two</button></div>')
    const leaveSecond = await open(second)
    const inert = () => [page, first, second].map((el) => el.hasAttribute("inert"))
    expect(inert()).toEqual([true, true, false])
    leaveFirst()
    expect(inert()).toEqual([true, true, false])
    leaveSecond()
    expect(inert()).toEqual([false, false, false])
  })
})
