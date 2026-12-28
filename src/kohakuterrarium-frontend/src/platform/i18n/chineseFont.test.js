import { readFileSync } from "node:fs"

import { beforeEach, expect, it, vi } from "vitest"

import { SUPPORTED_LOCALES } from "./locale"

const WINDOWS = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/143.0.0.0 Safari/537.36"
const LINUX = "Mozilla/5.0 (X11; Linux x86_64) Chrome/143.0.0.0 Safari/537.36"
const PHONE = "Mozilla/5.0 (Linux; Android 15; Pixel 9) Chrome/143.0.0.0 Mobile Safari/537.36"
const IPHONE = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Safari/604.1"
const MAC = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Version/18.0 Safari/605.1.15"

beforeEach(() => {
  vi.resetModules()
  document.head.replaceChildren()
})

// The font is megabytes: it must not come where nobody sees it, and must come where the text is thin.
it.each([
  ["zh-TW", WINDOWS, 0, 1],
  ["zh-TW", WINDOWS, 10, 1],
  ["zh-TW", LINUX, 0, 1],
  ["zh-TW", LINUX, 5, 0], // an Android tablet that asks for the pages of a computer
  ["zh-TW", PHONE, 5, 0],
  ["zh-TW", IPHONE, 5, 0],
  ["zh-TW", MAC, 0, 0],
  ["zh-CN", WINDOWS, 0, 0],
  ["en", WINDOWS, 0, 0],
])("a page in %s on %s with %i fingers has %i style sheets of the font", async (...row) => {
  const [locale, userAgent, maxTouchPoints, sheets] = row
  vi.stubGlobal("navigator", { userAgent, maxTouchPoints })
  const { bringFont } = await import("./chineseFont")
  bringFont(locale)
  bringFont(locale)
  expect(document.head.querySelectorAll('link[rel="stylesheet"]')).toHaveLength(sheets)
  vi.unstubAllGlobals()
})

// The code editor takes them from there; without it the computer draws them in a font of its own.
it("every language whose signs Inter lacks names a font for them", () => {
  const sheet = readFileSync("src/style.css", "utf8")
  const others = SUPPORTED_LOCALES.filter(
    (code) => new Intl.Locale(code).maximize().script !== "Latn",
  )
  expect(others.length).toBeGreaterThan(3)
  const named = others.filter((code) =>
    new RegExp(`:root:lang\\(${code}\\) \\{[^}]*--kt-font-han:`).test(sheet),
  )
  expect(named).toEqual(others)
})
