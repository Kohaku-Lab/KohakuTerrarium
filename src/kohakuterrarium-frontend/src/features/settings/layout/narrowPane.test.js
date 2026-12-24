import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it } from "vitest"
import { h, nextTick, ref } from "vue"

import SettingsLayout from "./SettingsLayout.vue"
import { fakePaneWidth } from "@/design/split/testing/paneWidth"
import { useDensity } from "@/platform/device/useDensity"

const groups = [
  {
    id: "g",
    label: "G",
    sections: [
      { id: "a", label: "Models" },
      { id: "b", label: "Storage" },
    ],
  },
]
let page, pane
const seen = (selector) => page.get(selector).isVisible()
beforeEach(() => {
  setActivePinia(createPinia())
  useDensity().setOverride("regular")
})
afterEach(() => {
  page.unmount()
  pane.restore()
  useDensity().setOverride("auto")
})

it("shows the list or the section in a narrow pane, and what was typed there stays", async () => {
  pane = fakePaneWidth(1000)
  const at = ref("a")
  const Page = () =>
    h(
      SettingsLayout,
      { groups, modelValue: at.value, "onUpdate:modelValue": (id) => (at.value = id) },
      () => h("input", { id: "field" }),
    )
  page = mount(Page, { global: { plugins: [ElementPlus] }, attachTo: document.body })
  await nextTick()
  expect([seen("[data-settings-nav]"), seen("#field")]).toEqual([true, true])
  await page.get("#field").setValue("half a word")

  await pane.resize(380)
  expect([seen("[data-settings-nav]"), seen("#field")]).toEqual([false, true])
  await page.get("[data-settings-list]").trigger("click")
  expect([seen("[data-settings-nav]"), seen("#field")]).toEqual([true, false])
  await page
    .findAll("[data-settings-nav] button")
    .find((button) => button.text().includes("Storage"))
    .trigger("click")
  expect([seen("[data-settings-nav]"), seen("#field")]).toEqual([false, true])
  expect(page.get("header h2").text()).toBe("Storage")

  await pane.resize(1000)
  expect([seen("[data-settings-nav]"), seen("#field")]).toEqual([true, true])
  expect(page.get("#field").element.value).toBe("half a word")
})
