import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { enterPage } from "@/platform/keyboard/focus/regions"

const START = "<textarea data-region-start></textarea>"
let page
let other

/** The page draws where one starts; an observer hears of it a little later. */
async function draws() {
  page.innerHTML = START
  await Promise.resolve()
}

beforeEach(() => {
  vi.useFakeTimers()
  document.body.innerHTML = "<button>elsewhere</button><section></section>"
  other = document.querySelector("button")
  page = document.querySelector("section")
})
afterEach(() => {
  vi.useRealTimers()
  document.body.innerHTML = ""
})

describe("a page that a key opened", () => {
  it("has the focus where one starts, however long that takes to be drawn", async () => {
    enterPage(page)
    expect(document.activeElement).toBe(page)
    vi.advanceTimersByTime(60_000)
    await draws()
    expect(document.activeElement).toBe(page.firstChild)
  })

  it("leaves the focus to a user who went elsewhere, and does not take it later", async () => {
    enterPage(page)
    other.focus()
    await draws()
    expect(document.activeElement).toBe(other)
    page.focus()
    await draws()
    expect(document.activeElement).toBe(page)
  })
})
