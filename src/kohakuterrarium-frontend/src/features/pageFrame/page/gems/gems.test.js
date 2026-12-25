import { readFileSync } from "node:fs"

import { describe, expect, it, vi } from "vitest"

import { GEM_TOKENS } from "@/features/markdown/code/gemTokens"

import { buildPageFile, buildSrcdoc } from "@/features/pageFrame/appDocument.js"
import { gemsReady, wantsGems, withGems } from "./gems.js"

// Vitest gives an empty text for a style sheet; the page gets the file.
const sheet = vi.hoisted(() => ({ css: "" }))
vi.mock("./kohaku-gems.css?raw", () => ({
  get default() {
    return sheet.css
  },
}))
sheet.css = readFileSync("src/features/pageFrame/page/gems/kohaku-gems.css", "utf-8")

const LINK = '<link rel="stylesheet" href="kohaku-gems">'
const BUTTON = ".kg-btn.main {"
const times = (text, part) => text.split(part).length - 1

describe("Kohaku Gems in a page", () => {
  it.each([
    [LINK, true],
    ["<link href=kohaku-gems rel=stylesheet>", true],
    ["<link rel='stylesheet' href='kohaku-gems.css'/>", true],
    ['<link rel="stylesheet" href="https://esm.sh/kohaku-gems">', false],
    ['<link rel="stylesheet" href="kohaku-gems-2">', false],
    [`<!-- ${LINK} -->`, false],
    [`<script>const page = '${LINK}'</script>`, false],
    ["<p>kohaku-gems</p>", false],
  ])("%s asks for it: %s", (html, asks) => {
    expect(wantsGems(html)).toBe(asks)
  })

  it("stands in the place of the link, in the frame and in a saved file, and nowhere else", async () => {
    const own = "<style>.kg-btn.main{color:red}</style>"
    const page = `<!doctype html>\n${LINK}${LINK}\n${own}\n<script>const copy = '${LINK}'\nboom()</script>`
    await gemsReady(page)
    const args = {
      html: page,
      hosts: [],
      init: { title: "a" },
      theme: { scheme: "dark", vars: {} },
    }
    for (const made of [buildSrcdoc(args), buildPageFile(args)]) {
      expect(times(made, BUTTON)).toBe(1)
      expect(made.indexOf(BUTTON)).toBeLessThan(made.indexOf(own))
      expect(times(made, LINK)).toBe(1)
      expect(made).toContain(`const copy = '${LINK}'`)
      const [before, after] = [page, made].map((text) =>
        text.slice(text.lastIndexOf("<!doctype html>")),
      )
      expect(after.slice(0, after.indexOf("boom()")).split("\n").length).toBe(
        before.slice(0, before.indexOf("boom()")).split("\n").length,
      )
    }
    const plain = "<!doctype html><h1>An old page</h1>"
    expect(withGems(plain)).toBe(plain)
  })

  it("has the colours of KT and loads nothing", () => {
    const value = (name) => new RegExp(`--kg-${name}: ([^;]+);`).exec(sheet.css)?.[1]
    for (const [name, light] of Object.entries(GEM_TOKENS.light)) {
      const dark = GEM_TOKENS.dark[name]
      expect([name, value(name)]).toEqual([
        name,
        light === dark ? light : `light-dark(${light}, ${dark})`,
      ])
    }
    expect(sheet.css).not.toMatch(/url\((?!["']?data:)|@import|<\/style/)
  })
})
