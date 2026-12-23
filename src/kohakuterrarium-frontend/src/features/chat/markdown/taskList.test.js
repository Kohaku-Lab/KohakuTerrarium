import MarkdownIt from "markdown-it"
import { expect, it } from "vitest"

import { applyTaskListRule } from "./taskList.js"

const md = new MarkdownIt()
applyTaskListRule(md)
const drawn = (text) => {
  const host = document.createElement("div")
  host.innerHTML = md.render(text)
  return host
}

it("draws a box for each task and keeps the rest of the text", () => {
  const host = drawn("- [x] **routes** done\n- [ ] legend\n\n1. [X] first")
  const boxes = [...host.querySelectorAll(".kt-task > .kt-task__box")]
  expect(boxes.map((box) => box.getAttribute("aria-checked"))).toEqual(["true", "false", "true"])
  expect([...host.querySelectorAll("li")].map((li) => li.textContent.trim())).toEqual([
    "routes done",
    "legend",
    "first",
  ])
  expect(host.querySelector("li strong").textContent).toBe("routes")
})

it("leaves brackets anywhere else as they are", () => {
  const host = drawn("- see [x] there\n- [y] no\n- `[ ] code`\n\n[x] not a list")
  expect(host.querySelector(".kt-task__box")).toBeNull()
  expect(host.textContent).toContain("[x] not a list")
})
