// @vitest-environment node
/** What is written for the screen is measured by the page, which the user may have made larger. */

import { readdirSync, readFileSync } from "node:fs"
import { join } from "node:path"

import postcss from "postcss"
import { expect, it } from "vitest"

import { pageScreen } from "../../../scripts/postcss-page-screen.mjs"

const built = (css) => postcss([pageScreen()]).process(css, { from: undefined }).css

it.each([
  ["a{height:60dvh}", "a{height:calc(60 * var(--kt-vh))}"],
  ["a{margin-top:-.5vh}", "a{margin-top:calc(-.5 * var(--kt-vh))}"],
  ["a{width:calc(100vw - 2rem)}", "a{width:calc(calc(100 * var(--kt-vw)) - 2rem)}"],
  [
    "a{top:env(safe-area-inset-top, 0px)}",
    "a{top:calc(env(safe-area-inset-top, 0px) / var(--kt-zoom, 1))}",
  ],
  ["a{background:url(5vh.png)}b{--x-5vh:1;width:5em}", null],
  [":root{--kt-vh:calc(1dvh / var(--kt-zoom))}", null],
  ["@media (max-width:767px){a{top:0}}", "@container kt-screen (max-width:767px){a{top:0}}"],
  ["@media (pointer:coarse){html{top:0}}", null],
  [
    "@media (max-width:9px), (pointer:coarse) and (max-height:4px){a{top:0}}",
    "@container kt-screen (max-width:9px){a{top:0}}" +
      "@media (pointer:coarse){@container kt-screen (max-height:4px){a{top:0}}}",
  ],
])("%s", (written, made) => {
  expect(built(written).replaceAll("\n", "")).toBe(made ?? written)
})

it("refuses a rule in which the page would ask for its own size", () => {
  expect(() => built("@media (max-width:9px){html{top:0}}")).toThrow("own size")
})

const files = (folder) =>
  readdirSync(folder, { withFileTypes: true }).flatMap((one) => {
    const path = join(folder, one.name)
    return one.isDirectory() ? files(path) : [path]
  })

it("has no size of the screen in a script or a template, which the build does not see", () => {
  const bare = files("src")
    .filter((path) => /\.(vue|js)$/.test(path) && !/\.test\.js$/.test(path))
    .flatMap((path) => {
      const text = readFileSync(path, "utf-8")
        .replace(/<style[\s\S]*?<\/style>/g, "")
        .replace(/\/\*[\s\S]*?\*\/|^\s*\/\/.*$/gm, "")
        // Classes become styles, which the build does see.
        .replace(/\b[\w-]+(?::[\w-]+)*-\[[^\]\s]*\]/g, "")
      const found = text.match(
        /[\d.][dsl]?v[hw]\b|env\(safe-area-inset-\w+(, *\w+)?\)(?! ?\/ var\(--kt-zoom)/g,
      )
      return found ? [`${path}: ${found}`] : []
    })
  expect(bare, "use %, ownScreen() or `/ var(--kt-zoom, 1)`").toEqual([])
})
