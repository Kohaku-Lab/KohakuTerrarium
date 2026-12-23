import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import SessionBar from "./SessionBar.vue"
import { mountInSession } from "@/components/session-v2/phone/phoneHost"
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
