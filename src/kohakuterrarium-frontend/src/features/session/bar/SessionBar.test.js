import { createPinia, setActivePinia } from "pinia"
import { nextTick } from "vue"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import SessionBar from "./SessionBar.vue"
import { awayInstance } from "@/features/session/model/sessionModel"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { clearStatusItems, registerStatusItem } from "@/ext/kinds/statusItems"

beforeEach(() => {
  setActivePinia(createPinia())
  clearStatusItems()
})

afterEach(() => vi.restoreAllMocks())

/** Lays the bar out `width` wide: a tab is 40 and its label 50 when it shows, the name 100. */
function layOut(width) {
  const sizes = {
    clientWidth: (el) => (el.tagName === "HEADER" ? width : 0),
    scrollWidth: (el) => ("tabLabel" in el.dataset ? 50 : 100),
    offsetWidth(el) {
      if ("tabLabel" in el.dataset) return el.classList.contains("w-0") ? 0 : 50
      const labels = [...el.querySelectorAll("[data-tab-label]")]
      return labels.reduce((sum, label) => sum + 40 + (this.offsetWidth(label) ? 58 : 0), 0)
    },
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
  // Six tabs of 98, the name and the rest of the bar need 798.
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
  layOut(797)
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
  layOut(798)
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
