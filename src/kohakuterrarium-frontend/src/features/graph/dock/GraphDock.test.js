import { shallowMount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it } from "vitest"
import { nextTick, reactive } from "vue"

import { buildGraphModel, indexModel } from "@/features/graph/model/data/model"
import GraphDock from "./GraphDock.vue"

const creature = (id, status) => ({ creature_id: id, name: id, running: true, ...status })

/** A view of two creatures with `id` selected, as a new snapshot makes it. */
function shown(id, status = {}) {
  const model = buildGraphModel({
    graphs: [{ graph_id: "g", creatures: [creature("a", status), creature("b")] }],
  })
  const item = model.creatures.find((c) => c.id === id)
  return { model, index: indexModel(model), selected: { kind: "creature", item } }
}

beforeEach(() => setActivePinia(createPinia()))

it("keeps the question to remove a creature while the graph changes, until another is selected", async () => {
  const view = reactive(shown("a"))
  const w = shallowMount(GraphDock, { props: { view, actions: {} } })
  const asked = () => w.findComponent({ name: "ConfirmCard" }).exists()
  w.vm.requestDelete()
  await nextTick()
  expect(asked()).toBe(true)
  Object.assign(view, shown("a", { is_processing: true }))
  await nextTick()
  expect(asked()).toBe(true)
  Object.assign(view, shown("b"))
  await nextTick()
  expect(asked()).toBe(false)
})
