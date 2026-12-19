import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("mermaid", () => ({
  default: { initialize: vi.fn(), render: vi.fn(async () => ({ svg: "<svg></svg>" })) },
}))

import InlineUiBlock from "./InlineUiBlock.vue"

const CARDS = 40
const cards = Array.from(
  { length: CARDS },
  (_, i) => `<card title="Card ${i}"><text>body ${i}</text><stat label="n" value="${i}"/></card>`,
)
const TABLE_ROWS = JSON.stringify(Array.from({ length: 60 }, (_, i) => ({ n: `r${i}`, v: i })))
const CHART = '<chart kind="bar" labels={["a","b","c"]} series={[{"name":"s","data":[1,2,3]}]}/>'
const TABLE = `<table columns={["n","v"]} rows={${TABLE_ROWS}}/>`
const FULL = `<ui><state a={1}/><stack>${CHART}${TABLE}${cards.join("")}</stack></ui>`

function counter() {
  const updates = {}
  return {
    updates,
    mixin: {
      beforeUpdate() {
        const name = this.$.type.name || this.$.type.__name || "anon"
        updates[name] = (updates[name] || 0) + 1
      },
    },
  }
}

// Cut points that land between sibling nodes, as a paced stream would.
function cutPoints() {
  const points = []
  let at = FULL.indexOf(TABLE) + TABLE.length
  for (const card of cards) {
    at += card.length
    points.push(at)
  }
  return points
}

describe("InlineUiBlock while its source streams", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("re-renders only the nodes whose own spec changed", async () => {
    const { updates, mixin } = counter()
    const points = cutPoints()
    const wrapper = mount(InlineUiBlock, {
      props: { source: FULL.slice(0, points[0]), closed: false, streaming: true },
      global: { mixins: [mixin] },
    })
    for (const point of points.slice(1)) await wrapper.setProps({ source: FULL.slice(0, point) })
    await wrapper.setProps({ source: FULL, closed: true, streaming: false })

    expect(wrapper.findAll('[data-test="ktui-stat-value"]')).toHaveLength(CARDS)
    // Settled siblings keep their identity, so a growing tail does not redraw them.
    expect(updates.UiNode).toBeLessThanOrEqual(points.length)
    expect(updates.UiTable || 0).toBe(0)
    expect(updates.UiChart || 0).toBe(0)
  })
})
