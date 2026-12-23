import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"

import AddDialog from "./AddDialog.vue"
import ChipToggles from "./ChipToggles.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

const wiring = (props) => {
  const { wrapper } = mountInSession(AddDialog, {
    props,
    stubs: { ConfigPicker: true, LocalPathField: true, "el-select": true, "el-option": true },
  })
  return wrapper
    .findAllComponents(ChipToggles)
    .slice(0, 2)
    .map((c) => c.props("modelValue"))
}

it("puts a creature added from a channel into it both ways, and no other one", () => {
  expect(wiring({ kind: "creature", channel: "tasks" })).toEqual([["tasks"], ["tasks"]])
  expect(wiring({ kind: "creature" })).toEqual([[], []])
})
