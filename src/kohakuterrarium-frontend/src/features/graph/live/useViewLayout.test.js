import { describe, expect, it, vi } from "vitest"
import { computed, effectScope, reactive, ref } from "vue"

vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (k) => k }) }))

import { useViewLayout } from "./useViewLayout"

function deferred() {
  let resolve
  const promise = new Promise((r) => (resolve = r))
  return { promise, resolve }
}

const result = (name) => ({
  boxes: new Map([["a", { x: 0, y: 0, width: 10, height: 10 }]]),
  routes: new Map(),
  chosen: name,
  metrics: { crossings: 0 },
  tried: [],
})

function mount(run, more = {}) {
  const view = reactive({ viewportAspect: 1, positionOverrides: {}, layoutInfo: null })
  view.setLayoutInfo = (info) => (view.layoutInfo = info)
  const scope = effectScope()
  const layout = scope.run(() =>
    useViewLayout({
      view,
      input: computed(() => ({ nodes: [{ id: "a" }], edges: [], groups: [] })),
      structure: computed(() => "s"),
      run,
      sizeOf: () => ({ width: 10, height: 10 }),
      fitScope: computed(() => "f"),
      ...more,
    }),
  )
  return { view, scope, layout }
}

describe("useViewLayout", () => {
  it("publishes the finished layout of the view that is shown", async () => {
    const { view } = mount(async () => result("mine"))
    await vi.waitFor(() => expect(view.layoutInfo?.chosen).toBe("mine"))
  })

  it("lays out once for a canvas that learns its shape as it is put up", async () => {
    const run = vi.fn(async () => result("one"))
    const { view, layout } = mount(run)
    view.viewportAspect = 2
    await vi.waitFor(() => expect(layout.layoutEnds.value).toBe(1))
    expect(run.mock.calls.map(([, { aspect }]) => aspect)).toEqual([2])
  })

  it("drops a layout that finishes after its view was switched away", async () => {
    const slow = deferred()
    const run = vi.fn(() => slow.promise)
    const { view, scope } = mount(run)
    await vi.waitFor(() => expect(run).toHaveBeenCalled())
    view.setLayoutInfo({ chosen: "next view" })
    scope.stop()
    slow.resolve(result("stale"))
    await slow.promise
    await Promise.resolve()
    expect(view.layoutInfo.chosen).toBe("next view")
  })

  it("leaves all where they are when one joins a big team, and arranges a small one anew", async () => {
    for (const [size, runs] of [
      [20, 1],
      [3, 2],
    ]) {
      const card = (i) => ({ id: `n${i}`, kind: "creature", parent: null })
      const nodes = ref(Array.from({ length: size }, (_, i) => card(i)))
      const box = (n, i) => [n.id, { x: 0, y: i * 200, width: 210, height: 76 }]
      const run = vi.fn(async (p) => ({ ...result("one"), boxes: new Map(p.nodes.map(box)) }))
      const ids = computed(() => nodes.value.map((n) => n.id).join())
      const { layout } = mount(run, {
        input: computed(() => ({ nodes: nodes.value, edges: [], groups: [] })),
        structure: ids,
        placement: ids,
      })
      await vi.waitFor(() => expect(layout.layoutEnds.value).toBe(1))
      const before = layout.boxes.value.get("n1")
      nodes.value = [...nodes.value, card(size)]
      await vi.waitFor(() => expect(layout.boxes.value.size).toBe(size + 1))
      expect(run).toHaveBeenCalledTimes(runs)
      expect(layout.boxes.value.get("n1")).toMatchObject({ x: before.x, y: before.y })
    }
  })

  it("tells the end of a layout that failed, so nobody waits for its fit", async () => {
    const { layout } = mount(() => Promise.reject(new Error("no room")))
    await vi.waitFor(() => expect(layout.layoutEnds.value).toBe(1))
    expect([layout.fitSignal.value, layout.layoutError.value]).toEqual([0, "graph.layoutFailed"])
  })
})
