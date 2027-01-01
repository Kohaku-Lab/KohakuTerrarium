import { afterEach, expect, it, vi } from "vitest"

import { openRowMenu } from "./rowMenu"

afterEach(() => {
  document.body.innerHTML = ""
  window.getSelection().removeAllRanges()
})

function row(inside = "") {
  document.body.innerHTML = `<div id="row"><b>name</b>${inside}<button data-row-more></button></div>`
  const [el, more] = [document.querySelector("#row"), document.querySelector("button")]
  const opened = vi.fn()
  more.addEventListener("click", () => opened(more.getBoundingClientRect().x))
  el.addEventListener("contextmenu", openRowMenu)
  return { el, more, opened }
}
const rightClick = (target) => {
  target.dispatchEvent(new Event("pointerdown", { bubbles: true }))
  const init = { bubbles: true, cancelable: true, clientX: 40, clientY: 9 }
  return !target.dispatchEvent(new MouseEvent("contextmenu", init))
}

it("opens the menu of the row at the pointer, and afterwards at its button again", () => {
  const { el, more, opened } = row()
  expect(rightClick(el.querySelector("b"))).toBe(true)
  expect(opened).toHaveBeenCalledWith(40)
  more.dispatchEvent(new Event("pointerdown", { bubbles: true }))
  more.click()
  expect(opened).toHaveBeenLastCalledWith(0)
})

it("leaves links, fields and text that was selected to the browser", () => {
  const { el, opened } = row("<a href='#'>x</a><input />")
  expect(rightClick(el.querySelector("a"))).toBe(false)
  expect(rightClick(el.querySelector("input"))).toBe(false)
  window.getSelection().selectAllChildren(el.querySelector("b"))
  expect(rightClick(el.querySelector("b"))).toBe(false)
  expect(opened).not.toHaveBeenCalled()
})

it("leaves a row without a menu to the browser", () => {
  const { el, more } = row()
  more.remove()
  expect(rightClick(el)).toBe(false)
})
