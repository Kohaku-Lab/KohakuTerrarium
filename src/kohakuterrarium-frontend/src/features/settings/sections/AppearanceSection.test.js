import { mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import { chatPx, facesShown, looksMove, looksShown } from "@/features/looks/store/shown"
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

const layout = (wrapper) => wrapper.find("[data-test='settings-layout']")

it("picks this device's layout, and names a pinned desktop density as the desktop", async () => {
  useDensity().setOverride("regular")
  const wrapper = mount(AppearanceSection, { global: { plugins: [ElementPlus] } })
  const chosen = () => layout(wrapper).get("[aria-pressed=true]").text()
  const room = () => wrapper.find("[data-test='settings-room']")
  expect(room().exists()).toBe(false)
  expect(chosen()).toBe("Desktop")
  await layout(wrapper).findAll("button")[1].trigger("click")
  expect(useDensity().isCompact.value).toBe(true)
  expect(localStorage.getItem("kt.density.override")).toBe("compact")
  expect(chosen()).toBe("Phone")
  // Where the faces stand in a channel is asked only where they can stand elsewhere.
  expect(room().get("[aria-pressed=true]").text()).toBe("Beside the name")
  await room().findAll("button")[1].trigger("click")
  expect(room().get("[aria-pressed=true]").text()).toBe("In a column")
  expect(localStorage.getItem("kt.room.faces")).toBe("column")
  const said = () => layout(wrapper).text()
  const usual = said()
  await layout(wrapper).findAll("button")[2].trigger("click")
  expect([chosen(), said()]).toEqual(["Tablet", usual])
  const width = window.innerWidth
  window.innerWidth = 390
  window.dispatchEvent(new Event("resize"))
  await wrapper.vm.$nextTick()
  // It is chosen and has no room.
  expect(chosen()).toBe("Tablet")
  expect(said()).not.toBe(usual)
  window.innerWidth = width
  window.dispatchEvent(new Event("resize"))
  await layout(wrapper).findAll("button")[0].trigger("click")
  expect(localStorage.getItem("kt.density.override")).toBe(null)
  wrapper.unmount()
})

it("one switch takes all pictures away; the figure in the chat and the faces go each by itself", async () => {
  const wrapper = mount(AppearanceSection, { global: { plugins: [ElementPlus] } })
  const size = () => wrapper.find("[data-test='settings-looks-size']")
  expect(looksShown.value).toBe(true)
  expect(chatPx.value).toBe(160)
  await size().findAll("button")[0].trigger("click")
  expect([chatPx.value, facesShown.value, looksShown.value]).toEqual([0, true, true])
  await size().findAll("button")[3].trigger("click")
  await wrapper.get("[data-test='settings-looks-faces'] .el-switch").trigger("click")
  expect([chatPx.value, facesShown.value, looksShown.value]).toEqual([240, false, true])
  const movement = () => wrapper.find("[data-test='settings-looks-moves']")
  expect(looksMove.value).toBe(true)
  await movement().findAll("button")[1].trigger("click")
  expect([looksMove.value, movement().get("[aria-pressed=true]").text()]).toEqual([false, "Still"])
  await wrapper.get("[data-test='settings-looks'] .el-switch").trigger("click")
  expect([looksShown.value, facesShown.value]).toEqual([false, false])
  expect(size().exists()).toBe(false)
  await wrapper.get("[data-test='settings-looks'] .el-switch").trigger("click")
  expect([looksShown.value, facesShown.value, chatPx.value]).toEqual([true, false, 240])
  wrapper.unmount()
})
