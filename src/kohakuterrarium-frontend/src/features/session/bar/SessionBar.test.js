import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import SessionBar from "./SessionBar.vue"
import { awayInstance } from "@/state/sessions/members/creatures"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { clearStatusItems, registerStatusItem } from "@/ext/kinds/panels/statusItems"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import { useConversationsStore } from "@/state/sessions/conversations"

beforeEach(() => {
  setActivePinia(createPinia())
  clearStatusItems()
})

afterEach(() => vi.restoreAllMocks())

/** Lays the bar out `width` wide: the words of a label need 50, the name 100. */
function layOut(width) {
  const sizes = {
    clientWidth: (el) => (el.tagName === "HEADER" ? width : 0),
    scrollWidth: (el) => ("tabLabel" in el.dataset ? 50 : 100),
    offsetWidth: () => 0,
  }
  for (const [name, size] of Object.entries(sizes))
    vi.spyOn(
      name === "offsetWidth" ? HTMLElement.prototype : Element.prototype,
      name,
      "get",
    ).mockImplementation(function () {
      return size.call(sizes, this)
    })
}

it("folds the tabs to icons where their labels do not fit, but the chosen one", async () => {
  // Six tabs of 91 with their gaps, the name, two buttons and the rest of the bar need 806.
  let measure
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(callback) {
        measure = callback
      }
      observe() {}
      disconnect() {}
    },
  )
  layOut(805)
  const { wrapper, ctx } = mountInSession(SessionBar)
  await nextTick()
  const folded = () =>
    wrapper.findAll("[role=tab]").filter((tab) => tab.find("[data-tab-label]").classes("w-0"))
  expect(folded()).toHaveLength(5)
  expect(folded().map((tab) => tab.attributes("data-test"))).not.toContain("v2-tab-chat")
  for (const tab of folded()) expect(tab.attributes("title")).toBe(tab.text())
  measure()
  await nextTick()
  expect(folded()).toHaveLength(5)

  vi.restoreAllMocks()
  layOut(806)
  measure()
  await nextTick()
  expect(folded()).toHaveLength(0)
  expect(wrapper.get("[data-test=v2-tab-graph]").attributes("title")).toBeUndefined()

  // Where the chat is not shown, who waits for the user is named beside them and needs 144 more.
  _resetWaitingForTests()
  const asks = [{ creature: "worker", tool: "bash", text: "ls", count: 1 }]
  useConversationsStore().rows = [
    { runtime_id: "g1", is_live: true, waiting: ["worker"], asks, _receivedAt: 5 },
  ]
  await nextTick()
  expect(folded()).toHaveLength(0)
  ctx.setTab("graph")
  await nextTick()
  expect(wrapper.get("[data-test=waiting-line]").text()).toContain("ls")
  expect(folded()).toHaveLength(5)
  vi.restoreAllMocks()
  layOut(950)
  measure()
  await nextTick()
  expect(folded()).toHaveLength(0)
  _resetWaitingForTests()
  vi.unstubAllGlobals()
})

it("draws the status items of extensions between the tabs and stop, left ones first", () => {
  const item = (id, side) =>
    registerStatusItem({
      key: `ext:alpha/${id}`,
      pkg: "alpha",
      id,
      component: { template: `<span>${id}</span>` },
      options: { side },
    })
  item("clock", "right")
  item("branch", "left")
  const { wrapper } = mountInSession(SessionBar)
  expect(wrapper.get("[data-test='session-bar-items']").text()).toBe("branchclock")
})

it("shows a session whose machine is away as such, with nothing to stop", () => {
  const instance = { ...PHONE_INSTANCE, status: "running" }
  const chat = phoneChat({ processingByTab: { worker: true } })
  const here = mountInSession(SessionBar, { instance, chat }).wrapper
  expect(here.find("[class~='i-carbon-cloud-offline']").exists()).toBe(false)
  const stops = here.findAll("button").length
  const away = mountInSession(SessionBar, { instance: awayInstance(instance), chat }).wrapper
  expect(away.find("[class~='i-carbon-cloud-offline']").exists()).toBe(true)
  expect(away.findAll("button")).toHaveLength(stops - 1)
})
