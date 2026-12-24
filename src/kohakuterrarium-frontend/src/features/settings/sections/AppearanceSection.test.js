import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useDensity } from "@/platform/device/useDensity"
import { _resetShellKindForTests } from "@/platform/device/useShellKind"
import { settingsAPI } from "@/platform/api/api"
import { useGraphChatSize } from "@/platform/theme/graphChatSize"
import { useThemeStore } from "@/platform/theme/theme"

import AppearanceSection from "./AppearanceSection.vue"

vi.mock("@/platform/api/api", () => ({
  settingsAPI: { getUIPrefs: vi.fn(async () => ({ values: {} })), updateUIPrefs: vi.fn() },
}))

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetShellKindForTests()
})
afterEach(() => _resetShellKindForTests())

const layout = (wrapper) => wrapper.find("[data-test='settings-layout']").find(".el-segmented")

it("picks this device's layout, and names a pinned desktop density as the desktop", async () => {
  useDensity().setOverride("regular")
  const wrapper = mount(AppearanceSection, { global: { plugins: [ElementPlus] } })
  const chosen = () => layout(wrapper).find("input:checked").element.closest("label").textContent
  expect(chosen()).toBe("Desktop")
  await layout(wrapper).findAll("input")[1].setValue()
  expect(useDensity().isCompact.value).toBe(true)
  expect(localStorage.getItem("kt.density.override")).toBe("compact")
  expect(chosen()).toBe("Phone")
  await layout(wrapper).findAll("input")[0].setValue()
  expect(localStorage.getItem("kt.density.override")).toBe(null)
  wrapper.unmount()
})

it("sets the text of chats in the graph on this device alone, for every node at once", async () => {
  const wrapper = mount(AppearanceSection, { global: { plugins: [ElementPlus] } })
  const row = wrapper.find("[data-test='settings-graph-chat']")
  const inNode = useGraphChatSize()
  const [first, reading] = [inNode.size.value, useThemeStore().readingSize]
  expect(first).toBeLessThan(1)

  await row.find("[aria-label^='Larger']").trigger("click")
  expect(inNode.size.value).toBeGreaterThan(first)
  for (let i = 0; i < 12; i++) inNode.stepSize(-1)
  await wrapper.vm.$nextTick()
  expect(inNode.size.value).toBe(0.5)
  expect(row.find("[aria-label^='Smaller']").attributes("disabled")).toBeDefined()
  expect(row.text()).toContain("50%")

  await row.findAll("button").at(-1).trigger("click")
  expect(inNode.size.value).toBe(first)
  expect(useThemeStore().readingSize).toBe(reading)
  expect(settingsAPI.updateUIPrefs).not.toHaveBeenCalled()
  wrapper.unmount()
})
