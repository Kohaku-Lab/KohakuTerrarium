import MarkdownIt from "markdown-it"
import { expect, it } from "vitest"

import { applyLongNumberRule } from "./longNumbers.js"

const md = new MarkdownIt()
applyLongNumberRule(md)
const lists = (text) => {
  const host = document.createElement("div")
  host.innerHTML = md.render(text)
  return [...host.querySelectorAll("ol")].map((list) => list.dataset.digits || "")
}

it.each([
  ["counts from the first number on", "98. a\n99. b\n100. c", ["3"]],
  ["leaves a list up to 99 as it is", "98. a\n99. b", [""]],
  ["has the most room for a year and more", "2026. a", ["4"]],
  ["counts no items of a list inside", "99. a\n    - x\n    - y", [""]],
  ["looks at a list inside by itself", "1. a\n\n   100. x", ["", "3"]],
])("%s", (_, text, digits) => {
  expect(lists(text)).toEqual(digits)
})
