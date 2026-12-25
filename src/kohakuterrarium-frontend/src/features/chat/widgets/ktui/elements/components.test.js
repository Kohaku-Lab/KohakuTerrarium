import { flushPromises, mount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"

import UiTree from "./UiTree.vue"
import {
  filterRows,
  formatCell,
  sortRows,
  tableColumns,
} from "@/features/chat/widgets/ktui/live/runtime.js"

function mountSpec(root, state = {}) {
  const widget = {
    id: "w_1",
    renderer: "kt.ui",
    version: 1,
    title: "",
    spec: { version: 1, state, root },
    state: {},
    surface: "chat",
    interactive: true,
    closed: false,
    fallback: "",
  }
  const host = {
    send: vi.fn(),
    setState: vi.fn(),
    close: vi.fn(),
    openInCanvas: vi.fn(),
    theme: {},
  }
  return mount(UiTree, { props: { widget, host } })
}

describe("kt.ui batch b: progress, sparkline, table, tree", () => {
  it("sorts and filters a table locally and formats its columns", async () => {
    const columns = [
      "name",
      { key: "price", label: "Price", format: "currency", currency: "USD" },
      { key: "share", format: "percent", digits: 1 },
    ]
    const rows = [
      { name: "beta", price: 20, share: 0.5 },
      { name: "alpha", price: 1234.5, share: 0.25 },
      { name: "gamma", price: null, share: 0.125 },
    ]
    const w = mountSpec({ type: "table", sortable: true, filter: true, columns, rows })
    const names = () => w.findAll(".ktui-table tbody tr").map((r) => r.find("td").text())
    expect(names()).toEqual(["beta", "alpha", "gamma"])
    expect(w.findAll(".ktui-table tbody tr")[1].text()).toContain("$1,234.50")
    expect(w.findAll(".ktui-table tbody tr")[1].text()).toContain("25.0%")
    const [byName, byPrice] = w.findAll('[data-test="ktui-sort"]')
    await byPrice.trigger("click")
    expect(names()).toEqual(["beta", "alpha", "gamma"])
    await byPrice.trigger("click")
    expect(names()).toEqual(["alpha", "beta", "gamma"])
    await byName.trigger("click")
    expect(names()).toEqual(["alpha", "beta", "gamma"])
    expect(w.findAll("th")[0].attributes("aria-sort")).toBe("ascending")
    await w.find('[data-test="ktui-table-filter"]').setValue("$1,2")
    expect(names()).toEqual(["alpha"])
    await w.find('[data-test="ktui-table-filter"]').setValue("zzz")
    expect(w.text()).toContain("No rows match the filter.")
  })

  it("opens and closes tree nodes locally, honouring per-node and tree defaults", async () => {
    const items = [
      {
        label: "src",
        badge: "dir",
        children: ["main.py", { label: "lib", open: false, children: ["x.py"] }],
      },
    ]
    const w = mountSpec({ type: "tree", items })
    expect(w.text()).toContain("main.py")
    expect(w.text()).not.toContain("x.py")
    const toggles = () => w.findAll('[data-test="ktui-tree-toggle"]')
    await toggles()[1].trigger("click")
    expect(w.text()).toContain("x.py")
    await toggles()[0].trigger("click")
    expect(w.text()).not.toContain("main.py")
    const closed = mountSpec({ type: "tree", open: false, items })
    expect(closed.text()).toContain("src")
    expect(closed.text()).not.toContain("main.py")
  })
})

// The chart code loads with the first chart.
const chartLoaded = () => vi.dynamicImportSettled().then(flushPromises)
/** The box of a bar from its path. */
function barBox(bar) {
  const points = [...bar.attributes("d").matchAll(/(-?[\d.]+),(-?[\d.]+)/g)]
  const [xs, ys] = [1, 2].map((at) => points.map((p) => Number(p[at])))
  return { left: Math.min(...xs), top: Math.min(...ys), bottom: Math.max(...ys) }
}

describe("kt.ui chart kinds", () => {
  it("stacks bars on the running total of each sign", async () => {
    const w = mountSpec({
      type: "chart",
      kind: "stacked",
      labels: ["a", "b"],
      series: [
        { name: "x", data: [1, 2] },
        { name: "y", data: [3, -1] },
      ],
    })
    await chartLoaded()
    const bars = w.findAll("path.ktui-chart-mark").map(barBox)
    expect(bars).toHaveLength(4)
    const [xa, xb, ya, yb] = bars
    expect(xa.left).toBe(ya.left)
    // The upper part starts one small gap above the lower one, so the total stays exact.
    expect(xa.top - ya.bottom).toBeCloseTo(2, 1)
    expect(xa.bottom - ya.top).toBeCloseTo((xa.bottom - xa.top) * 4, 1)
    expect(yb.top).toBeCloseTo(xb.bottom, 1)
  })
})

describe("kt.ui table runtime", () => {
  it("formats numbers, percentages, currencies and dates, and leaves text alone", () => {
    expect(formatCell(1234.5, { format: "number", digits: 1 })).toBe("1,234.5")
    expect(formatCell(0.256, { format: "percent", digits: 1 })).toBe("25.6%")
    expect(formatCell(-3, { format: "currency", currency: "eur" })).toContain("3.00")
    expect(formatCell("2026-01-05", { format: "date" })).toContain("2026")
    expect(formatCell("n/a", { format: "number" })).toBe("n/a")
    expect(formatCell(5, { format: "currency", currency: "NOT A CODE" })).toBe("5")
    expect(tableColumns([{ key: "p", format: "currency" }])[0].align).toBe("right")
  })

  it("sorts stably with empty cells last in both directions, and filters on shown text", () => {
    const [col] = tableColumns(["v"])
    const rows = [{ v: 2 }, { v: null }, { v: 1 }, { v: 2, tag: "second" }]
    expect(sortRows(rows, col, "asc").map((r) => r.v)).toEqual([1, 2, 2, null])
    expect(sortRows(rows, col, "asc")[2].tag).toBe("second")
    expect(sortRows(rows, col, "desc").map((r) => r.v)).toEqual([2, 2, 1, null])
    expect(filterRows(rows, [col], " 1 ")).toEqual([{ v: 1 }])
    expect(filterRows(rows, [col], "")).toBe(rows)
  })
})
