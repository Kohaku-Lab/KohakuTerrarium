import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import SessionBar from "./SessionBar.vue"
import { awayInstance } from "@/components/session-v2/model/sessionModel"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/components/session-v2/phone/phoneHost"
import { clearStatusItems, registerStatusItem } from "@/ext/statusItems"

beforeEach(() => {
  setActivePinia(createPinia())
  clearStatusItems()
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
