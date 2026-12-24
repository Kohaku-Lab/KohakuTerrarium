import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import SessionBar from "./SessionBar.vue"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { awayInstance } from "@/features/session/model/sessionModel"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { clearStatusItems, registerStatusItem } from "@/ext/kinds/statusItems"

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
  const { wrapper } = mountInSession(SessionBar)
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

it.each([
  ["on another machine", ["desk", "desk"], "desk"],
  ["on this one", ["_host"], null],
  ["across machines, which is on none", ["desk", "_host"], null],
])("names the machine of a session %s", async (_, homes, named) => {
  const creatures = homes.map((home_node, i) => ({
    name: `c${i}`,
    creature_id: `c${i}`,
    home_node,
  }))
  const instance = { ...PHONE_INSTANCE, home_node: homes[0], creatures }
  const sites = ["_host", "desk"].map((nodeId) => ({ nodeId, isHost: nodeId === "_host" }))
  useClusterStore().$patch({ mode: "lab-host", sites })
  const { wrapper } = mountInSession(SessionBar, { instance })
  await nextTick()
  const chip = wrapper.find("[data-test=session-machine]")
  expect(chip.exists() ? chip.text() : null).toBe(named)
})
