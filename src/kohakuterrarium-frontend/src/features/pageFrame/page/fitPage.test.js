import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { fitPage } from "./fitPage.js"

/** A page in a frame: its window, and what reached the host. */
function framed(state = {}, { fetch, ...inside } = {}) {
  const iframe = document.body.appendChild(document.createElement("iframe"))
  const win = iframe.contentWindow
  const kt = {
    theme: { scheme: "dark" },
    state: { get: () => structuredClone(state), set: vi.fn() },
    openLink: vi.fn(),
    on: vi.fn(),
  }
  win.kt = kt
  win.fetch = fetch
  const call = vi.fn()
  const note = vi.fn()
  fitPage(win, { call, note, ...inside })
  return { win, kt, call, note }
}

beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  vi.useRealTimers()
  document.body.innerHTML = ""
})

describe("what the frame tells of a page", () => {
  it.each([
    ["https://tiles.example/1.png", "img-src", false],
    ["https://data.example/now", "connect-src", false],
    ["wss://data.example/now", "connect-src", false],
    ["http://data.example/now", "connect-src", true],
    ["https://data.example:8443/now", "connect-src", true],
    ["https://video.example/1", "frame-src", true],
  ])("a blocked host, once, and whether it can be allowed: %s %s", (blockedURI, part, closed) => {
    const { win, note } = framed()
    for (let times = 0; times < 2; times++) {
      const event = new win.Event("securitypolicyviolation")
      win.document.dispatchEvent(Object.assign(event, { blockedURI, effectiveDirective: part }))
    }
    const { host } = new URL(blockedURI)
    expect(note.mock.calls).toEqual([["kt/error", expect.objectContaining({ host, closed })]])
  })

  it("a request that fails, once and without its query, and the page still gets its answer", async () => {
    const answers = {
      "https://a.example/old?key=1": { ok: false, type: "cors", status: 404 },
      "https://a.example/now": { ok: true, type: "cors", status: 200 },
      "https://a.example/far": { ok: false, type: "opaque", status: 0 },
    }
    const { win, note } = framed(
      {},
      {
        fetch: async (address) => answers[address] || Promise.reject(new TypeError("no")),
      },
    )
    for (const [address, answer] of Object.entries(answers)) {
      expect(await win.fetch(address)).toBe(answer)
      await win.fetch(address)
    }
    await expect(win.fetch("https://b.example/x")).rejects.toThrow("no")
    vi.runAllTimers()
    expect(note.mock.calls.map(([, { message, quiet }]) => [message, quiet])).toEqual([
      ["the request to https://a.example/old failed: status 404", true],
      [expect.stringContaining("https://b.example/x failed: no answer"), true],
    ])
  })
})

describe("what the frame gives a page", () => {
  it("storage that is kept with the page's state, once for all changes of a moment", () => {
    const { win, kt } = framed({ localStorage: { best: "7" } })
    const { localStorage: local, sessionStorage: session } = win
    expect([local.best, local.getItem("best"), local.getItem("none"), local.none]).toEqual([
      "7",
      "7",
      null,
      undefined,
    ])
    local.setItem("n", 1)
    local.name = "Ann"
    delete local.best
    session.setItem("tab", "2")
    expect([Object.keys(local), local.length, local.key(1)]).toEqual([["n", "name"], 2, "name"])
    vi.runAllTimers()
    expect(kt.state.set.mock.calls).toEqual([[{ localStorage: { n: "1", name: "Ann" } }]])
    local.clear()
    vi.runAllTimers()
    expect(kt.state.set).toHaveBeenLastCalledWith({ localStorage: {} })
  })

  it("a full storage says so, as a browser's does, and loses nothing", () => {
    const { win, kt } = framed()
    win.localStorage.setItem("small", "x")
    expect(() => win.localStorage.setItem("big", "字".repeat(20_000))).toThrow(
      expect.objectContaining({ name: "QuotaExceededError" }),
    )
    vi.runAllTimers()
    expect(kt.state.set).toHaveBeenLastCalledWith({ localStorage: { small: "x" } })
  })

  it.each([
    ["https://example.org/a", ["https://example.org/a"]],
    ["//example.org/a", ["https://example.org/a"]],
    ["other.html", []],
    ["mailto:a@example.org", []],
  ])("a link to %s does not take the page away", (href, asked) => {
    const { win, kt } = framed()
    win.document.body.innerHTML = `<a href="${href}"><b>x</b></a>`
    const click = new win.MouseEvent("click", { bubbles: true, cancelable: true, composed: true })
    win.document.querySelector("b").dispatchEvent(click)
    expect(click.defaultPrevented).toBe(true)
    expect(kt.openLink.mock.calls.flat()).toEqual(asked)
  })

  it.each([
    ['<a href="#part">x</a>', false],
    ['<a href="#" onclick="event.preventDefault()">x</a>', true],
  ])("the page keeps its own links: %s", (html, prevented) => {
    const { win, kt } = framed()
    win.document.body.innerHTML = html
    const link = win.document.querySelector("a")
    link.addEventListener("click", (event) => prevented && event.preventDefault())
    const click = new win.MouseEvent("click", { bubbles: true, cancelable: true, composed: true })
    link.dispatchEvent(click)
    expect(click.defaultPrevented).toBe(prevented)
    expect(kt.openLink).not.toHaveBeenCalled()
  })
})
