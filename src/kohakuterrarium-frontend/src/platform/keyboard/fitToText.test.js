import { afterEach, expect, it, vi } from "vitest"

import { fitToText } from "./fitToText"

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.body.replaceChildren()
})

/** A field in the page with `text`, and its height at each moment something was measured. */
function field(text) {
  const el = document.createElement("textarea")
  document.body.append(el)
  el.value = text
  const seen = []
  vi.spyOn(Element.prototype, "scrollHeight", "get").mockImplementation(function () {
    seen.push(el.style.height)
    return this.value.length
  })
  return { el, seen }
}

it("measures beside the field, which keeps its height until it has the new one", () => {
  const { el, seen } = field("a".repeat(80))
  el.style.height = "60px"
  fitToText(el)
  expect(el.style.height).toBe("80px")
  el.value = "a"
  fitToText(el)
  expect(el.style.height).toBe("1px")
  expect(new Set(seen)).toEqual(new Set(["60px", "80px"]))
  expect(document.querySelectorAll("textarea")).toHaveLength(1)
})

it("leaves it to a browser that can do it", () => {
  vi.stubGlobal("CSS", { supports: (name) => name === "field-sizing" })
  const { el } = field("a".repeat(80))
  fitToText(el)
  expect(el.style.height).toBe("")
})
