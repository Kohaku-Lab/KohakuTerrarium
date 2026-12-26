import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { savesToPhone } from "./phoneSaves.js"

/** An app that keeps what a page gives it: the files by their names, and the addresses. */
function phone({ full = false } = {}) {
  const kept = { files: {}, urls: [] }
  const open = new Map()
  return {
    kept,
    saveBegin: (name, type) => open.set(open.size + 1, { name, type, parts: [] }).size,
    savePart: (id, base64) => !full && !!open.get(id).parts.push(Buffer.from(base64, "base64")),
    saveEnd(id, whole) {
      const { name, type, parts } = open.get(id)
      kept.files[name] = whole ? { type, bytes: Buffer.concat(parts) } : null
    },
    saveUrl: (address, name) => kept.urls.push([address, name]),
  }
}

let frame
beforeEach(() => {
  frame = document.body.appendChild(document.createElement("iframe"))
})
afterEach(() => frame.remove())

/** The window of a page in the app; `save` presses a link there, in the page or in none. */
function pageIn(app, inFrame = false) {
  const win = frame.contentWindow
  let made = 0
  win.URL.createObjectURL = () => `blob:kt/${(made += 1)}`
  win.URL.revokeObjectURL = () => {}
  win.KohakuBridge = app
  win.document.head.innerHTML = '<base href="https://kt.example/">'
  // The frame of an app gets the function as text.
  new Function(`return ${savesToPhone}`)()(win, inFrame)
  const browserSaves = vi.fn((event) => event.preventDefault())
  win.document.addEventListener("click", (event) => event.defaultPrevented || browserSaves(event))
  function save(href, name, inPage) {
    const link = win.document.createElement("a")
    link.href = href
    if (name != null) link.download = name
    if (inPage) win.document.body.append(link)
    link.click()
    link.remove()
  }
  return { win, save, browserSaves }
}

it.each([[true], [false]])("gives the app what a page made, in the page: %s", async (inPage) => {
  const app = phone()
  const { win, save } = pageIn(app)
  // Longer than what goes over in one part, and of every byte.
  const bytes = new Uint8Array(2_500_001).map((_, at) => (at * 31) & 255)
  const url = win.URL.createObjectURL(new win.Blob([bytes], { type: "image/png" }))
  save(url, "週 1.png", inPage)
  win.URL.revokeObjectURL(url)
  await vi.waitFor(() => expect(app.kept.files).toHaveProperty(["週 1.png"]))
  const { type, bytes: got } = app.kept.files["週 1.png"]
  expect(type).toBe("image/png")
  expect(got.equals(Buffer.from(bytes))).toBe(true)
})

it("ends a file that the phone has no room for", async () => {
  const app = phone({ full: true })
  const { win, save } = pageIn(app)
  save(win.URL.createObjectURL(new win.Blob(["text"])), "a.txt")
  await vi.waitFor(() => expect(app.kept.files).toEqual({ "a.txt": null }))
})

it("gives the app the address of a file, and leaves an ordinary link and another server alone", () => {
  const app = phone()
  const { save, browserSaves } = pageIn(app)
  save("https://kt.example/a", "", false)
  save("https://kt.example/b", "b.md", true)
  save("data:text/plain,hi", "c.txt", true)
  expect(browserSaves).not.toHaveBeenCalled()
  save("https://kt.example/page", null, true)
  save("https://elsewhere.example/d", "d", true)
  expect(browserSaves).toHaveBeenCalledTimes(2)
  expect(app.kept.urls).toEqual([
    ["https://kt.example/a", ""],
    ["https://kt.example/b", "b.md"],
    ["data:text/plain,hi", "c.txt"],
  ])
})

it("has the page around a frame open every address, and saves what the frame made", async () => {
  const app = phone()
  const { win, save, browserSaves } = pageIn(app, true)
  const asked = []
  const hear = ({ data }) => asked.push([data.method, data.params.url])
  window.addEventListener("message", hear)
  save("https://kt.example/api/a", "a", false)
  save("https://elsewhere.example/b", "b", true)
  save("data:text/plain,hi", "c.txt", true)
  save(win.URL.createObjectURL(new win.Blob(["text"])), "d.txt", true)
  await vi.waitFor(() => expect(app.kept.files).toHaveProperty(["d.txt"]))
  await vi.waitFor(() => expect(asked).toHaveLength(2))
  window.removeEventListener("message", hear)
  expect(asked).toEqual([
    ["kt/openLink", "https://kt.example/api/a"],
    ["kt/openLink", "https://elsewhere.example/b"],
  ])
  expect(app.kept.urls).toEqual([["data:text/plain,hi", "c.txt"]])
  expect(browserSaves).not.toHaveBeenCalled()
})

it("leaves a page alone that no phone shows", () => {
  const { save, browserSaves } = pageIn(undefined)
  save("https://kt.example/a", "a", true)
  expect(browserSaves).toHaveBeenCalledOnce()
})
