// @vitest-environment node
import { computed, ref } from "vue"
import { expect, it } from "vitest"

import { useLines } from "./useLines"

const NAMES = ["planner", "coder", "tester"]
const EDGES = [
  { id: "p-c", kind: "wire", source: "planner", target: "coder", layoutLabel: "todo" },
  { id: "p-t", kind: "wire", source: "planner", target: "tester", layoutLabel: "todo" },
  { id: "c-t", kind: "wire", source: "coder", target: "tester", layoutLabel: "patch" },
]

function drawingOf() {
  const states = ref({})
  const places = ref(
    new Map(NAMES.map((id, i) => [id, { x: i * 330, y: i * 40, width: 208, height: 76 }])),
  )
  const lines = useLines({
    view: { edgeStyle: "orthogonal" },
    drawing: computed(() => ({
      nodes: NAMES.map((id) => ({ id, kind: "creature", creature: { state: states.value[id] } })),
      edges: EDGES.map((e) => ({ ...e })),
      groups: [{ id: "g", creatureIds: [...NAMES], channelIds: [] }],
    })),
    closed: places,
    boxes: computed(() => new Map(places.value)),
    heldId: ref(null),
    routes: ref(new Map()),
    chosen: ref("layered-right"),
  })
  const ways = () => lines.lines.value.map((e) => lines.drawnBy(e).points)
  return { lines, states, places, ways }
}

it("a creature that starts or stops working leads no line anew, a creature that moves does", () => {
  const { lines, states, places, ways } = drawingOf()
  const [before, labels] = [ways(), lines.labels.value]
  expect(before.map((points) => points.length > 1)).toEqual([true, true, true])
  expect(labels.size).toBeGreaterThan(0)
  for (const state of ["working", "idle", "working"]) {
    states.value = { coder: state }
    expect(ways().map((points, i) => points === before[i])).toEqual([true, true, true])
    expect(lines.labels.value).toBe(labels)
  }

  places.value = new Map(places.value).set("coder", { x: 330, y: 300, width: 208, height: 76 })
  const [first, , last] = ways()
  expect(first.at(-1).y).toBeGreaterThan(300)
  expect(last[0].y).toBeGreaterThan(300)
})
