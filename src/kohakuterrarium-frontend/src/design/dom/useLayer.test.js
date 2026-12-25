import { mount } from "@vue/test-utils"
import { afterEach, expect, it } from "vitest"
import { nextTick, ref } from "vue"

import { useLayer } from "@/design/dom/useLayer"

const Listed = {
  setup() {
    const open = ref(false)
    const el = ref(null)
    useLayer(el, { close: () => (open.value = false), list: true })
    return { open, el }
  },
  template: `<div><button id="own" @click="open = !open"><i>list</i></button><button id="other">x</button><ul v-if="open" ref="el"><li>a</li></ul></div>`,
}

let page
afterEach(() => page.unmount())

function press(selector) {
  const el = page.get(selector).element
  el.dispatchEvent(new Event("pointerdown", { bubbles: true }))
  el.dispatchEvent(new Event("click", { bubbles: true }))
  return nextTick()
}
const isOpen = () => page.find("ul").exists()

it("closes a list by Escape, by its own button and by a press beside it, not by one inside", async () => {
  page = mount(Listed, { attachTo: document.body })
  await press("i")
  expect(isOpen()).toBe(true)
  await press("li")
  expect(isOpen()).toBe(true)
  await press("i")
  expect(isOpen()).toBe(false)

  await press("#own")
  await press("#other")
  expect(isOpen()).toBe(false)

  await press("#own")
  // The focus is not in the list.
  page.get("#other").element.focus()
  document.activeElement.dispatchEvent(
    new KeyboardEvent("keydown", { key: "Escape", bubbles: true, cancelable: true }),
  )
  await nextTick()
  expect(isOpen()).toBe(false)
})
