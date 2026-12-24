import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import SessionRow from "./SessionRow.vue"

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
})
