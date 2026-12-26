import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import SessionRow from "./SessionRow.vue"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"
import { useRoomsStore } from "@/state/rooms/rooms"

const running = (hosts) => ({ id: "g1", name: "g1", hosts, creatures: [], size: 1, counts: {} })
const machine = (hosts) => {
  const row = mount(SessionRow, { props: { session: running(hosts) } })
  const said = row.find("[data-test=lab-machine]")
  return said.exists() ? said.text() : ""
}

beforeEach(() => setActivePinia(createPinia()))

describe("a running session on the phone", () => {
  it("says on which other machine it runs", () => {
    expect(machine(["desk"])).toContain("desk")
    expect(machine(["_host", "desk"])).toContain("desk")
    expect(machine(["_host"])).toBe("")
  })

  it("counts what is new in the channels of a team, not every turn that ended", () => {
    const last = { sender: "ann", sender_id: "ann_1", ts: 2, text: "It is **done**" }
    const quiet = { last: { ...last, ts: 3, text: "later" }, new: 0 }
    useRoomsStore().sessions = { g1: { shop: { last, new: 2 }, texts: quiet } }
    const row = mount(SessionRow, { props: { session: running(["_host"]), finished: 7 } })
    expect(row.get("[data-test=lab-room]").text()).toBe("#shop · ann: It is done")
    expect(row.text()).toContain("2")
    expect(row.text()).not.toContain("7")
  })

  it("names inline UI and pictures of the last message, in the words of the user", async () => {
    localStorage.setItem("kt-locale", "de")
    await loadLocale("de")
    useLocaleStore().setLocale("de")
    const text = "Look [image map.png]\n<ui><stat label='jars' value='3'/></ui>"
    const last = { sender: "ann", sender_id: "ann_1", ts: 2, text }
    useRoomsStore().sessions = { g1: { shop: { last, new: 0 } } }
    const row = mount(SessionRow, { props: { session: running(["_host"]) } })
    const line = row.get("[data-test=lab-room]")
    expect(line.text()).toContain("ann: Look")
    expect(line.text()).not.toContain("jars")
    await vi.waitFor(() => expect(line.text()).toBe("#shop · ann: Look [Bild map.png] [Inline-UI]"))
  })
})
