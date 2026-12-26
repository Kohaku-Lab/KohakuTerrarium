// @vitest-environment node
import { readFileSync } from "node:fs"
import { expect, it } from "vitest"

it("keeps a pull or an edge swipe from reloading or leaving the page", () => {
  const css = readFileSync("src/style.css", "utf8")
  expect(css).toMatch(/html,\s*body\s*\{[^}]*overscroll-behavior:\s*none/)
})
