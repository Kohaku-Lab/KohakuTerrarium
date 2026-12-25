import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { installCutWords } from "./cutWords"

const LONG = "a name that does not fit into its row"
let stop

/** A line of `room` pixels with words of `needs`, as the browser would measure them. */
function line(html, { room, needs }) {
  document.body.innerHTML = html
  const words = document.querySelector("[data-words]")
  words.style.textOverflow = "ellipsis"
  const size = { room, needs }
  Object.defineProperty(words, "clientWidth", { get: () => size.room })
  Object.defineProperty(words, "scrollWidth", { get: () => size.needs })
  return { words, size }
}

const pass = (element) => element.dispatchEvent(new MouseEvent("mouseover", { bubbles: true }))
function point(element) {
  pass(element)
  vi.advanceTimersByTime(200)
}

beforeEach(() => {
  vi.useFakeTimers()
  stop = installCutWords()
})
afterEach(() => {
  stop()
  vi.useRealTimers()
  document.body.innerHTML = ""
})

it("shows the whole text of a cut line, from what lies in it too", () => {
  const { words } = line(`<p data-words><b>${LONG}</b></p>`, { room: 40, needs: 200 })
  point(words.firstChild)
  expect(words.title).toBe(LONG)
})

it("measures nothing that only passes under the mouse", () => {
  const { words } = line(`<p data-words>${LONG}</p>`, { room: 40, needs: 200 })
  const measured = vi.spyOn(window, "getComputedStyle")
  for (let i = 0; i < 20; i++) pass(words)
  expect(measured).not.toHaveBeenCalled()
  point(words)
  expect(words.title).toBe(LONG)
})

it("says nothing about a line that fits, and stops when it fits again", () => {
  const { words, size } = line(`<p data-words>${LONG}</p>`, { room: 300, needs: 200 })
  point(words)
  expect(words.hasAttribute("title")).toBe(false)
  size.room = 40
  point(words)
  expect(words.title).toBe(LONG)
  size.room = 300
  point(words)
  expect(words.hasAttribute("title")).toBe(false)
})

it("follows the text and leaves a title that was there", () => {
  const { words } = line(`<a><p data-words>${LONG}</p></a>`, { room: 40, needs: 200 })
  point(words)
  words.textContent = "another one"
  point(words)
  expect(words.title).toBe("another one")
  const kept = line(`<a title="Rename"><p data-words>${LONG}</p></a>`, { room: 40, needs: 200 })
  point(kept.words)
  expect(kept.words.hasAttribute("title")).toBe(false)
  expect(kept.words.parentElement.title).toBe("Rename")
})
