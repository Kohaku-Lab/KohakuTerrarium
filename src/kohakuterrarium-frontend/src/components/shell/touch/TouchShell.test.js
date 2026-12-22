import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { nextTick, ref } from "vue"

import { _resetShellKindForTests } from "@/composables/useShellKind"
import { _resetTouchHistoryForTests } from "@/nav/touchHistory"
import { useTabsStore } from "@/stores/tabs"

import TouchShell from "./TouchShell.vue"
import { _resetWaitingForTests } from "./waiting/useWaiting"

const isOpen = ref(false)
vi.mock("@/composables/useSoftKeyboard", () => ({ useSoftKeyboard: () => ({ isOpen }) }))

vi.mock("@/utils/api", () => ({ sessionAPI: { listOpen: vi.fn(async () => []) } }))

const stubs = { TabContent: true }
let wrapper

function start(width, height) {
  window.innerWidth = width
  window.innerHeight = height
  _resetShellKindForTests()
  wrapper = mount(TouchShell, { global: { stubs }, attachTo: document.body })
}
const header = () => wrapper.find("[data-test=touch-header]")

beforeEach(() => {
  setActivePinia(createPinia())
  _resetWaitingForTests()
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
  useTabsStore().openTab({ kind: "settings", id: "settings" })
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

it("shows the four main pages in a bar that a page on top and the keyboard take away", async () => {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "dashboard", id: "dashboard" })
  start(390, 844)
  const nav = () => wrapper.find("[data-test=touch-nav]")
  await nav().find("[data-test=touch-nav-settings]").trigger("click")
  expect(tabs.activeId).toBe("settings")
  expect(wrapper.find("[data-test=touch-back]").exists()).toBe(false)
  isOpen.value = true
  await nextTick()
  expect(nav().isVisible()).toBe(false)
  isOpen.value = false
  tabs.openTab({ kind: "session-viewer", id: "session:nightly", name: "nightly" })
  await nextTick()
  expect(nav().exists()).toBe(false)
  expect(wrapper.find("[data-test=touch-title]").text()).toBe("nightly")
  await wrapper.find("[data-test=touch-back]").trigger("click")
  expect(tabs.activeId).toBe("settings")
})

it("goes to the Lab from the back button when no page lies behind", async () => {
  const tabs = useTabsStore()
  tabs.openTab({ kind: "graph", id: "graph" })
  start(390, 844)
  await flushPromises()
  await wrapper.find("[data-test=touch-back]").trigger("click")
  expect(tabs.activeId).toBe("dashboard")
})
