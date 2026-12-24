import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import PartsColumn from "./PartsColumn.vue"

const part = (id, lead) => ({ id, icon: "", title: id, lead, lines: [], from: "", empty: "" })
const shown = (does) => [part("who", "Reads mail"), part("does", does)]
const marked = (w) =>
  w.findAll("[data-fresh]").map((one) => one.attributes("data-test").replace("row", "part"))

describe("PartsColumn", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("marks a part whose words change until it is opened, and starts anew with another creature", async () => {
    const w = mount(PartsColumn, { props: { parts: shown("read"), creature: "post" } })
    expect(marked(w)).toEqual([])
    await w.setProps({ parts: shown("read, write") })
    expect(marked(w)).toEqual(["raise-part-does"])
    await w.find("[data-test='raise-part-does']").trigger("click")
    expect(w.emitted("open")).toEqual([["does"]])
    expect(marked(w)).toEqual([])
    await w.setProps({ parts: shown("grep"), creature: "tea" })
    expect(marked(w)).toEqual([])
  })
})
