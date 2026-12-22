import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import { _resetShellKindForTests } from "@/composables/useShellKind"
import { _resetTouchHistoryForTests } from "@/nav/touchHistory"
import { useTabsStore } from "@/stores/tabs"

import CompactShell from "./CompactShell.vue"

const isOpen = ref(false)
vi.mock("@/composables/useSoftKeyboard", () => ({ useSoftKeyboard: () => ({ isOpen }) }))

const stubs = { CompactHeader: true, CompactRailDrawer: true, TabContent: true }
let wrapper

function start(width, height) {
  window.innerWidth = width
  window.innerHeight = height
  _resetShellKindForTests()
  wrapper = mount(CompactShell, { global: { stubs }, attachTo: document.body })
}
const header = () => wrapper.findComponent({ name: "CompactHeader" })

beforeEach(() => {
  setActivePinia(createPinia())
  isOpen.value = false
})
afterEach(async () => {
  wrapper.unmount()
  await new Promise((resolve) => setTimeout(resolve, 20))
  _resetTouchHistoryForTests()
  window.innerWidth = 1400
  window.innerHeight = 800
  _resetShellKindForTests()
})

it.each([
  ["on its side", 844, 390, false],
  ["upright", 390, 844, true],
])("with the keyboard up, a phone %s shows the header: %s", async (_name, width, height, shown) => {
  start(width, height)
  expect(header().isVisible()).toBe(true)
  isOpen.value = true
  await nextTick()
  expect(header().isVisible()).toBe(shown)
})

it("lets Back leave the page it shows", async () => {
  start(390, 844)
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  tabs.openTab({ kind: "settings", id: "settings" })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 20))
  window.history.back()
  await new Promise((resolve) => setTimeout(resolve, 40))
  expect(tabs.activeId).toBe("dashboard")
})
