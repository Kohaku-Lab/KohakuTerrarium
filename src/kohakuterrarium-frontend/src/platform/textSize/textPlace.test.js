import { mount } from "@vue/test-utils"
import { afterEach, beforeEach, expect, it } from "vitest"

import { vTextPlace } from "@/platform/textSize/textPlace"
import { canResize, resetTextSize, resizeText, textSize } from "@/platform/textSize/sizes"
import { TEXT_PLACES } from "@/platform/textSize/places"

const Panes = {
  directives: { textPlace: vTextPlace },
  template: `<div>
    <div v-text-place="'graphDetails'" class="outer"><p class="around" />
      <div v-text-place="'files'"><p class="tree" /></div>
    </div>
    <div v-text-place="'fileText'"><input class="editor" /></div>
    <div v-text-place="false"><p class="picture" /></div>
    <p class="page" />
  </div>`,
}
let wrapper
const at = (name) => wrapper.get(`.${name}`).element
const send = (target, event) => {
  target.dispatchEvent(event)
  return event
}
const wheel = (name, deltaY, more = { ctrlKey: true }) =>
  send(at(name), new WheelEvent("wheel", { deltaY, bubbles: true, cancelable: true, ...more }))
const key = (value, more = {}) =>
  send(
    document.activeElement,
    new KeyboardEvent("keydown", {
      key: value,
      ctrlKey: true,
      bubbles: true,
      cancelable: true,
      ...more,
    }),
  )
const point = (name) => send(at(name), new MouseEvent("pointerover", { bubbles: true }))
const sizes = () =>
  Object.keys(TEXT_PLACES).filter((place) => textSize(place) !== TEXT_PLACES[place].usual)

beforeEach(() => (wrapper = mount(Panes, { attachTo: document.body })))
afterEach(() => {
  wrapper.unmount()
  Object.keys(TEXT_PLACES).forEach(resetTextSize)
})

it("ctrl+wheel sizes the innermost place under the pointer and nothing else", () => {
  expect(wheel("tree", -120).defaultPrevented).toBe(true)
  expect(sizes()).toEqual(["files"])
  expect(textSize("files")).toBeCloseTo(TEXT_PLACES.files.usual + 0.1)
  expect(wheel("tree", 120, {}).defaultPrevented).toBe(false)
  expect(wheel("page", 120).defaultPrevented).toBe(false)
  expect(wheel("picture", 120).defaultPrevented).toBe(false)
  for (let i = 0; i < 4; i++) wheel("tree", 12)
  expect(sizes()).toEqual([])
})

it("the keys size the place used last, with the pointer or by typing", () => {
  at("editor").focus()
  key("+")
  expect(sizes()).toEqual(["fileText"])
  point("tree")
  key("-")
  expect(textSize("files")).toBeLessThan(TEXT_PLACES.files.usual)
  key("a", { ctrlKey: false })
  key("0")
  expect(sizes()).toEqual(["files"])
  point("page")
  at("editor").blur()
  expect(key("+").defaultPrevented).toBe(false)
})

it("stays in the range, and is there again when another window changed it", () => {
  for (let i = 0; i < 30; i++) resizeText("chat", 1)
  expect([textSize("chat"), canResize("chat", 1), canResize("chat", -1)]).toEqual([
    TEXT_PLACES.chat.max,
    false,
    true,
  ])
  localStorage.setItem("kt.textSizes", JSON.stringify({ files: 99, chat: "x" }))
  window.dispatchEvent(new StorageEvent("storage", { key: "kt.textSizes" }))
  expect([textSize("chat"), textSize("files")]).toEqual([
    TEXT_PLACES.chat.usual,
    TEXT_PLACES.files.max,
  ])
})
