import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { defineComponent, h, nextTick, ref } from "vue"

import SettingsLayout from "@/features/settings/layout/SettingsLayout.vue"
import { useInnerPage } from "./innerPage"
import { useDensity } from "@/platform/device/useDensity"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"

const wait = () => new Promise((resolve) => setTimeout(resolve, 40))
const open = ref("")
const shown = ref(true)
const back = vi.fn(() => (open.value = ""))
const Section = defineComponent({
  props: { title: { type: Function, default: () => open.value } },
  setup(props) {
    useInnerPage({ title: props.title, back, isOpen: () => Boolean(open.value) })
    return () => h("p", open.value || "the list")
  },
})
const groups = [{ id: "g", label: "G", sections: [{ id: "a", label: "Models" }] }]

let page
beforeEach(() => {
  setActivePinia(createPinia())
  useDensity().setOverride("compact")
  open.value = ""
  shown.value = true
  back.mockClear()
  window.history.pushState({ start: true }, "")
})
afterEach(async () => {
  page.unmount()
  await wait()
  _resetTouchHistoryForTests()
  useDensity().setOverride("auto")
})
const show = (props = {}) =>
  mount(SettingsLayout, {
    props: { groups, modelValue: "a", revealRequest: 1 },
    slots: { default: () => (shown.value ? h(Section, props) : null) },
    global: { plugins: [ElementPlus] },
  })
const bar = () => page.get("[data-test='settings-page'] header").text()
const tapBack = () => page.get("[data-test='touch-back']").trigger("click")

it("names the open page in the bar, and Back leads out of it before it leaves the section", async () => {
  page = show()
  expect(bar()).toBe("Models")
  open.value = "my-model"
  await nextTick()
  expect(bar()).toBe("my-model")
  await tapBack()
  expect(back).toHaveBeenCalledOnce()
  await nextTick()
  expect(bar()).toBe("Models")
  await tapBack()
  expect(back).toHaveBeenCalledOnce()
  expect(page.find("[data-settings-nav]").exists()).toBe(true)
})

it("starts with the list on a phone, also when another section stands in for one that loads", async () => {
  page = mount(SettingsLayout, {
    props: { groups, modelValue: "later" },
    global: { plugins: [ElementPlus] },
  })
  await nextTick()
  await page.setProps({ modelValue: "a" })
  expect(page.find("[data-settings-nav]").exists()).toBe(true)
})

it("keeps the section's name for a page without one, and the browser's Back closes it", async () => {
  page = show({ title: () => "" })
  open.value = "my-model"
  await wait()
  expect(bar()).toBe("Models")
  window.history.back()
  await wait()
  expect(back).toHaveBeenCalledOnce()
  expect(page.find("[data-test='settings-page']").exists()).toBe(true)
})

it("forgets the page of a section that is gone", async () => {
  page = show()
  open.value = "my-model"
  await nextTick()
  expect(bar()).toBe("my-model")
  shown.value = false
  await nextTick()
  expect(bar()).toBe("Models")
})
