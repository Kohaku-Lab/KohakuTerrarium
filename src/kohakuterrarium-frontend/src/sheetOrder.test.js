import { afterEach, describe, expect, it } from "vitest"

import { placeSheet, sheetOrder } from "../scripts/vite-sheet-order.mjs"

describe("a stylesheet loaded later", () => {
  const sheet = (name) =>
    Object.assign(document.createElement("link"), {
      rel: "stylesheet",
      href: `/assets/${name}-x1.css`,
    })
  const order = () =>
    [...document.querySelectorAll("link")].map((link) => /assets\/(.*)-x1/.exec(link.href)[1])

  afterEach(() => document.head.replaceChildren())

  it("goes before the sheets that are meant to win over it", () => {
    for (const name of ["element-plus", "startup", "icons", "utilities"])
      document.head.append(sheet(name))
    // The icons are only named until they load.
    document.head.children[2].rel = "prefetch"
    document.head.children[2].dataset.later = ""
    for (const name of ["styles-views", "session", "element-views", "styles-touch"])
      placeSheet(sheet(name))
    expect(order()).toEqual([
      "element-plus",
      "element-views",
      "startup",
      "styles-views",
      "styles-touch",
      "icons",
      "utilities",
      "session",
    ])
  })

  it("goes to the end of a page without them", () => {
    document.head.append(sheet("other"))
    placeSheet(sheet("element-views"))
    expect(order()).toEqual(["other", "element-views"])
  })

  it("is placed by the helper Vite loads styles with, or the build stops", () => {
    const transform = (code) =>
      sheetOrder().transform.call(
        {
          error: (text) => {
            throw new Error(text)
          },
        },
        code,
        "\0vite/preload-helper.js",
      )
    expect(transform("a(); document.head.appendChild(link);").code).toContain("placeSheet(link)")
    expect(() => transform("another()")).toThrow(/preload helper/)
  })
})
