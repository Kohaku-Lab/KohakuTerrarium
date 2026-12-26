// @vitest-environment node
import { expect, it } from "vitest"
import { effectScope, nextTick, ref } from "vue"

import { useElements } from "./useElements"

const card = (id, x, extra = {}) => ({ id, type: "creature", position: { x, y: 0 }, ...extra })
const line = (id, source, target, lit = false) => ({ id, source, target, data: { lit } })

/** A view beside what Vue Flow holds, which takes a list whenever it is given another one. */
function flow(nodes, edges) {
  const [ofNodes, ofEdges] = [ref(nodes), ref(edges)]
  const held = new Map()
  const given = effectScope().run(() =>
    useElements({
      nodes: () => ofNodes.value,
      edges: () => ofEdges.value,
      findNode: (id) => held.get(id),
      findEdge: (id) => held.get(id),
    }),
  )
  const lists = { nodes: null, edges: null }
  const take = () => {
    for (const [kind, now] of [
      ["nodes", given.shownNodes.value],
      ["edges", given.shownEdges.value],
    ]) {
      if (lists[kind] === now) continue
      for (const e of lists[kind] || []) held.delete(e.id)
      for (const e of now) held.set(e.id, { ...e })
      lists[kind] = now
    }
  }
  take()
  return {
    held,
    lists,
    async show(nextNodes, nextEdges = ofEdges.value) {
      ofNodes.value = nextNodes
      ofEdges.value = nextEdges
      await nextTick()
      take()
    },
  }
}

it("writes what changed to the elements there are, and gives no list for it", async () => {
  const f = flow([card("a", 0), card("b", 100)], [line("ab", "a", "b"), line("ba", "b", "a")])
  const [before, still] = [{ ...f.lists }, { ...f.held.get("ba") }]
  await f.show([card("a", 40), card("b", 100)], [line("ab", "a", "b", true), line("ba", "b", "a")])
  expect(f.lists).toEqual(before)
  expect(f.lists.edges).toBe(before.edges)
  expect(f.held.get("a").position.x).toBe(40)
  expect(f.held.get("ab").data.lit).toBe(true)
  expect(f.held.get("ba").data).toBe(still.data)
})

it("takes back what Vue Flow itself moved or selected", async () => {
  const f = flow([card("a", 0, { selected: true }), card("b", 100)], [])
  Object.assign(f.held.get("a"), { selected: false })
  Object.assign(f.held.get("b"), { position: { x: 180, y: 0 }, selected: true })
  await f.show([card("a", 0, { selected: true }), card("b", 100)])
  expect(f.held.get("a").selected).toBe(true)
  expect(f.held.get("b").position.x).toBe(100)
})

it.each([
  ["comes", [line("ab", "a", "b"), line("ba", "b", "a")]],
  ["goes", []],
  ["joins another node", [line("ab", "a", "c")]],
])("gives a list when a line %s", async (_, edges) => {
  const nodes = [card("a", 0), card("b", 100), card("c", 200)]
  const f = flow(nodes, [line("ab", "a", "b")])
  await f.show(nodes, edges)
  expect([...f.held.values()].filter((e) => e.data)).toEqual(edges)
})
