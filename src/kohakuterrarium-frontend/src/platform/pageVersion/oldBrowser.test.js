/** What a browser that is too old for the page shows instead of a white one. */

import { readFileSync } from "node:fs"

import { Linter } from "eslint"
import { afterEach, expect, it, vi } from "vitest"

const ASK = /<script>([\s\S]*?)<\/script>/.exec(readFileSync("index.html", "utf8"))[1]
const TELL = readFileSync("public/old-browser.js", "utf8")
/** The files the page asked for since it was opened. */
let asked = []
const DARK = "rgb(26, 24, 22)"
const LIGHT = "rgb(242, 238, 232)"

/** Run `code` where `lacks` is missing. */
function runIn(code, lacks) {
  const { findLast } = Array.prototype
  const Old = function (pattern, flags) {
    if (lacks === "lookbehind" && pattern.includes("(?<=")) throw new SyntaxError("invalid group")
    return new RegExp(pattern, flags)
  }
  if (lacks === "findLast") delete Array.prototype.findLast
  try {
    new Function("RegExp", code)(Old)
  } finally {
    Object.defineProperty(Array.prototype, "findLast", {
      value: findLast,
      writable: true,
      configurable: true,
    })
  }
}

/** Open the page as index.html does; the words that lie over it, or null. */
function open(lacks) {
  asked = []
  vi.spyOn(document.head, "appendChild").mockImplementation((tag) => asked.push(tag.src))
  document.body.innerHTML = '<div id="app"></div>'
  runIn(ASK, lacks)
  if (lacks === "syntax")
    window.dispatchEvent(new ErrorEvent("error", { error: new SyntaxError("unexpected token") }))
  if (asked.includes("http://localhost/old-browser.js")) runIn(TELL, lacks)
  return document.querySelector("[role=alert]")
}

afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  localStorage.clear()
})

it.each([
  ["findLast", ["en-GB"], "dark", /^This browser is too old/, DARK],
  ["lookbehind", ["fr", "zh-HK"], "light", /^這個瀏覽器/, LIGHT],
  ["findLast", ["zh"], "dark", /^这个浏览器/, DARK],
  ["syntax", ["ja-JP"], "light", /^このブラウザ/, LIGHT],
  ["lookbehind", ["de-AT", "en"], "dark", /^Dieser Browser/, DARK],
  ["syntax", ["ko"], "dark", /^이 브라우저/, DARK],
  ["findLast", ["fr"], "light", /^This browser is too old/, LIGHT],
])("without %s, in %j and %s, it says so", (lacks, languages, theme, words, ground) => {
  vi.useFakeTimers()
  vi.stubGlobal("navigator", { languages, userAgent: "old" })
  localStorage.setItem("theme", theme)

  const shown = open(lacks)
  expect(shown.textContent).toMatch(words)
  expect(shown.style.backgroundColor).toBe(ground)
  vi.advanceTimersByTime(60_000)
  expect(shown.querySelector("button")).toBeNull()

  document.getElementById("app").append("the page")
  vi.advanceTimersByTime(500)
  shown.querySelector("button").click()
  expect(document.body.textContent).toBe("the page")

  // The same browser goes straight to the page, and reads it again when none comes.
  expect(open("findLast")).toBeNull()
  document.getElementById("app").append("the page")
  vi.advanceTimersByTime(60_000)
  expect(document.querySelector("[role=alert]")).toBeNull()
  open("findLast")
  vi.advanceTimersByTime(60_000)
  expect(document.querySelector("[role=alert]").textContent).toMatch(words)
})

it("costs a new browser nothing", () => {
  expect(open("")).toBeNull()
  expect(asked).toEqual([])
  // An error of a page that is there says nothing about the browser.
  document.getElementById("app").append("the page")
  window.dispatchEvent(new ErrorEvent("error", { error: new SyntaxError("bad JSON") }))
  expect(asked).toEqual([])
})

it.each([ASK, TELL])("is written so that such a browser can read it", (code) => {
  const old = { languageOptions: { ecmaVersion: 5, sourceType: "script" } }
  expect(new Linter().verify(code, old)).toEqual([])
})
