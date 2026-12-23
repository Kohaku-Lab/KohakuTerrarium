import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it } from "vitest"

import { buildGraphModel } from "@/features/graph/model/data/model"
import { DEFAULT_LAYERS, projectGraph } from "@/features/graph/model/data/projection"
import BusView from "./BusView.vue"

it("shows since when the machine of a creature is away in the place of its model", () => {
  setActivePinia(createPinia())
  const noon = new Date()
  noon.setHours(12, 5, 0, 0)
  const far = { home_node: "desk", away_since: noon.getTime() / 1000, held: "stop" }
  const model = buildGraphModel({
    graphs: [
      {
        graph_id: "g",
        channels: [{ name: "docs" }],
        creatures: [
          { creature_id: "a", name: "near", running: true, model: "m1" },
          { creature_id: "b", name: "far", running: true, model: "m2", ...far },
        ],
      },
    ],
  })
  const projection = projectGraph(model, { sessionId: "g", layers: DEFAULT_LAYERS })
  const w = mount(BusView, { props: { view: { model, projection }, actions: {} } })
  expect(w.text()).toMatch(/near\s*m1/)
  expect(w.text()).toMatch(/far\s*away since 12:05.*stops once it is back/)
  expect(w.text()).not.toContain("m2")
  const cells = w.findAll(".kt-bus-cell[title]").map((cell) => cell.attributes("title"))
  expect(cells).toEqual([
    expect.not.stringContaining("once desk is back"),
    expect.stringContaining("can be changed once desk is back"),
  ])
})
