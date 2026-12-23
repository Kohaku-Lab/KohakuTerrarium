import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { useDensity } from "@/platform/device/useDensity"
import { _resetShellKindForTests } from "@/platform/device/useShellKind"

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
