import { afterEach, beforeEach, expect, it } from "vitest"
import { effectScope, ref } from "vue"

import { portPoint } from "@/features/graph/model/ports"
import { usePortPull } from "./usePortPull"

const creature = (id) => ({ id, kind: "creature", creature: { id, name: id, sessionId: "s" } })
const NODES = new Map(["here", "near", "away"].map((id) => [id, creature(id)]))
const BOXES = new Map(
  [...NODES.keys()].map((id, i) => [id, { x: 0, y: i * 200, width: 208, height: 76 }]),
)

let scope, made, lines
beforeEach(() => ([made, lines] = [[], []]))
afterEach(() => scope.stop())

function canvas() {
  scope = effectScope()
  return scope.run(() =>
    usePortPull({
      nodeOf: (id) => NODES.get(id),
      boxes: ref(BOXES),
      direction: ref("down"),
      edges: ref([]),
      flowPoint: (e) => ({ x: e.clientX, y: e.clientY }),
      zoom: () => 1,
      act: {
        allowed: () => true,
        waits: ({ id }) => (id === "away" ? "once it is back" : ""),
        join: ({ intent, source, target }) => made.push([intent, source.id, target.id]),
        line: ({ clientY }) => lines.includes(clientY) && made.push(["line"]),
        empty: ({ node }) => made.push(["new", node.id]),
      },
    }),
  )
}

const at = (type, { x, y }) =>
  Object.assign(new MouseEvent(type, { clientX: x, clientY: y, button: 0 }), { pointerId: 1 })

/** Pull from a port of `from` to `point`; what the page knows before letting go. */
function pull({ state, onPress }, from, port, point) {
  const start = portPoint(BOXES.get(from), { kind: "creature", port }, "down")
  onPress(at("pointerdown", start), from, port)
  window.dispatchEvent(at("pointermove", point))
  const before = { offered: [...state.targets.keys()], to: state.to?.node.id, waits: state.waits }
  window.dispatchEvent(at("pointerup", point))
  return before
}
const middleOf = (id) => ({ x: 100, y: BOXES.get(id).y + 40 })
const EMPTY = { x: 900, y: 900 }

it.each([
  ["to one that is here", "here", "near", ["near"], "near", "", [["wire", "here", "near"]]],
  ["to one that is away", "here", "away", ["near"], undefined, "once it is back", []],
  ["from one that is away", "away", "here", [], undefined, "once it is back", []],
  ["from one that is away to nowhere", "away", null, [], undefined, "once it is back", []],
  ["to nowhere", "here", null, ["near"], undefined, "", [["new", "here"]]],
])("a line %s", (_, from, onto, offered, to, waits, result) => {
  const before = pull(canvas(), from, "give", onto ? middleOf(onto) : EMPTY)
  expect(before).toEqual({ offered, to, waits })
  expect(made).toEqual(result)
})

it("a finger between two nodes takes the port it is closest to, whichever area it touched", () => {
  const { state, onPress } = canvas()
  const lower = portPoint(BOXES.get("near"), { kind: "creature", port: "take" }, "down")
  const finger = { x: lower.x + 6, y: lower.y - 20 }
  onPress(at("pointerdown", finger), "here", "give")
  window.dispatchEvent(at("pointerup", finger))
  expect([state.from.node.id, state.from.port]).toEqual(["near", "take"])
})

const TAKE = portPoint(BOXES.get("near"), { kind: "creature", port: "take" }, "down")
const HEAR = portPoint(BOXES.get("near"), { kind: "creature", port: "hear" }, "down")
const above = ({ x, y }, by) => ({ x, y: y - by })

it.each([
  ["beside a port, on a line: the line", "touch", null, above(TAKE, 20), [["line"]], undefined],
  ["on the port itself: the port", "touch", null, above(TAKE, 4), [], "take"],
  ["of a mouse beside a port: the port", "mouse", null, above(TAKE, 20), [], "take"],
  ["after a first port: the end", "touch", "give", above(TAKE, 20), [["wire", "here", "near"]]],
  [
    "on the port that does not fit: the one that does",
    "touch",
    "give",
    HEAR,
    [["wire", "here", "near"]],
  ],
])("a tap %s", (_, pointerType, first, point, result, picked) => {
  const { state, onPress, pick } = canvas()
  lines = [TAKE.y - 20, TAKE.y - 4]
  if (first) pick("here", first)
  const by = (type) => Object.assign(at(type, point), { pointerType })
  onPress(by("pointerdown"), "near", "take")
  window.dispatchEvent(by("pointerup"))
  expect(made).toEqual(result)
  expect(state.from?.port).toBe(picked)
})
