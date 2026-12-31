import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { expect, it } from "vitest"

import LeftBehindBar from "@/features/shell/macro/LeftBehindBar.vue"
import { leftBehind } from "@/state/tabs/leftBehind"

it("tells what stayed behind above the page until it is closed", async () => {
  setActivePinia(createPinia())
  const wrapper = mount(LeftBehindBar)
  const bar = () => wrapper.find("[data-test=left-behind]")
  expect(bar().exists()).toBe(false)
  leftBehind.value = [
    { creature: "cook", kind: "tool", name: "group_wire" },
    { kind: "server", name: "diary" },
  ]
  await nextTick()
  for (const name of ["cook", "group_wire", "diary"]) expect(bar().text()).toContain(name)
  const room = () => document.documentElement.style.getPropertyValue("--kt-top-bar")
  expect(room()).not.toBe("")
  await wrapper.get("[data-test=left-behind-close]").trigger("click")
  expect(bar().exists()).toBe(false)
  expect(room()).toBe("")
  wrapper.unmount()
})
