// @vitest-environment node
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { effectScope, nextTick, reactive } from "vue"

import { usePlaceCard } from "./usePlaceCard"

const wire = (id, source = "a", target = "b") => ({ id, kind: "wire", source, target })
const shown = (...edges) => ({
  projection: { edges, groups: [] },
  index: new Map(edges.map((item) => [item.id, { kind: "edge", item }])),
})

let scope
beforeEach(() => vi.useFakeTimers())
afterEach(() => {
  scope.stop()
  vi.useRealTimers()
})

function open(...edges) {
  const view = reactive({ ...shown(...edges), selection: { id: edges[0].id } })
  view.select = (kind, id) => (view.selection = { kind, id })
  scope = effectScope()
  const card = scope.run(() => usePlaceCard(view))
  card.show({ x: 0, y: 0 }, { id: edges[0].id })
  return { view, card }
}

// A changed wire is removed and made anew, and a snapshot may come in between.
it.each([
  ["changed", wire("w2")],
  ["turned around", wire("w2", "b", "a")],
])("keeps its card on a wire that was %s", async (_, changed) => {
  const { view, card } = open(wire("w1"))
  Object.assign(view, shown())
  await nextTick()
  Object.assign(view, shown(changed))
  await nextTick()
  vi.runAllTimers()
  await nextTick()
  expect(card.subject.value).toMatchObject({ kind: "edge", id: "w2" })
  expect(view.selection.id).toBe("w2")
})

it("closes when its line is gone for good, or something else is selected", async () => {
  const { view, card } = open(wire("w1"), wire("other", "a", "c"))
  Object.assign(view, shown(wire("other", "a", "c")))
  await nextTick()
  vi.runAllTimers()
  expect(card.card.value).toBeNull()

  view.select("edge", "other")
  card.show({ x: 0, y: 0 }, { id: "other" })
  view.select("creature", "a")
  await nextTick()
  expect(card.card.value).toBeNull()
})
