import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import UiChart from "@/features/chat/widgets/ktui/UiChart.vue"

let resize = null
function atWidth(width) {
  vi.stubGlobal(
    "ResizeObserver",
    class {
      constructor(run) {
        this.run = run
      }
      observe(el) {
        resize = async (next) => {
          Object.defineProperty(el, "clientWidth", { value: next, configurable: true })
          this.run()
          await nextTick()
        }
      }
      disconnect() {}
    },
  )
  return async (props) => {
    const w = mount(UiChart, { props, attachTo: document.body })
    await nextTick()
    await resize?.(width)
    return w
  }
}
const texts = (w, name) => w.findAll(`[data-test="ktui-chart-${name}"]`).map((e) => e.text())
const box = (w) => w.find(".ktui-chart-box")
const tip = (w) => w.find('[data-test="ktui-chart-tip"]')
const point = (el, type, x, y, more = {}) =>
  el.element.dispatchEvent(
    Object.assign(new MouseEvent(type, { clientX: x, clientY: y, bubbles: true }), more),
  )

afterEach(() => {
  document.body.innerHTML = ""
  resize = null
  vi.unstubAllGlobals()
})

describe("kt.ui charts", () => {
  it("draws at the real width with round steps, and follows a resize", async () => {
    const w = await atWidth(520)({
      kind: "bar",
      labels: ["Mon", "Tue", "Wed"],
      series: [{ name: "visits", data: [812, 1240, 973] }],
    })
    const svg = w.find("svg.ktui-chart-svg")
    expect(svg.attributes("width")).toBe("520")
    expect(svg.attributes("preserveAspectRatio")).toBeUndefined()
    expect(texts(w, "value-tick")).toEqual(["0", "500", "1,000", "1,500"])
    expect(w.findAll(".ktui-chart-value").map((v) => v.text())).toEqual(["812", "1,240", "973"])
    await resize(320)
    expect(svg.attributes("width")).toBe("320")
  })

  it("keeps bars at most 24 pixels wide and puts names under their middle", async () => {
    const w = await atWidth(900)({ kind: "bar", labels: ["a", "b"], series: [{ data: [1, -2] }] })
    const xs = w.findAll("path.ktui-chart-mark").map((bar) => {
      const at = [...bar.attributes("d").matchAll(/(-?[\d.]+),/g)].map((m) => Number(m[1]))
      return [Math.min(...at), Math.max(...at)]
    })
    for (const [low, high] of xs) expect(high - low).toBeCloseTo(24, 1)
    const places = w.findAll('[data-test="ktui-chart-place"]')
    places.forEach((p, i) =>
      expect(Number(p.attributes("x"))).toBeCloseTo((xs[i][0] + xs[i][1]) / 2, 1),
    )
    expect(texts(w, "value-tick")).toContain("-2")
  })

  it("lays few bars with long names down so that each can be read", async () => {
    const labels = ["Reading the whole source tree", "Writing the first draft", "Checking"]
    const w = await atWidth(420)({ kind: "bar", labels, series: [{ data: [3, 2, 1] }] })
    expect(texts(w, "place")).toHaveLength(3)
    expect(texts(w, "place")[2]).toBe("Checking")
    const ys = w.findAll('[data-test="ktui-chart-place"]').map((p) => Number(p.attributes("y")))
    expect(new Set(ys).size).toBe(3)
  })

  it("keeps the first number of the axis inside where long names stand above their bars", async () => {
    const labels = ["Reading the whole source tree", "Writing the first draft"]
    const w = await atWidth(234)({ kind: "bar", labels, series: [{ data: [30, 20] }] })
    expect(w.find('[data-test="ktui-chart-place"]').attributes("x")).toBe("0")
    const zero = w.find('[data-test="ktui-chart-value-tick"]')
    expect(zero.text()).toBe("0")
    expect(Number(zero.attributes("x"))).toBeGreaterThan(3)
  })

  it("shows only the names that fit of a long row", async () => {
    const many = Array.from({ length: 200 }, (_, i) => i)
    const w = await atWidth(340)({
      kind: "bar",
      labels: many.map(String),
      series: [{ data: many }],
    })
    expect(w.findAll("path.ktui-chart-mark")).toHaveLength(199)
    expect(texts(w, "place")).toEqual(["0", "50", "100", "150"])
    expect(w.findAll(".ktui-chart-value")).toHaveLength(0)
  })

  it("names lines at their ends, and in a legend when the ends or the width are too close", async () => {
    const series = [
      { name: "input", data: [1, 9] },
      { name: "output", data: [2, 3] },
    ]
    const draw = atWidth(600)
    const w = await draw({ kind: "line", labels: ["a", "b"], series })
    expect(texts(w, "end")).toEqual(["input", "output"])
    expect(texts(w, "legend")).toEqual([])
    await resize(340)
    expect(texts(w, "end")).toEqual([])
    expect(texts(w, "legend")[0]).toContain("output")
    const close = [1, 2, 3, 4].map((n) => ({ name: `s${n}`, data: [n * 20, 50] }))
    const near = await draw({ kind: "line", labels: ["a", "b"], series: close })
    expect(texts(near, "end")).toEqual([])
    expect(texts(near, "legend")[0]).toContain("s4")
  })

  it("uses the four series colours in their order, and one line and others beyond four", async () => {
    const lines = (n) =>
      Array.from({ length: n }, (_, i) => ({ name: `m${i + 1}`, data: [i, i + 1] }))
    const colors = (w) => w.findAll(".ktui-chart-line").map((l) => l.attributes("stroke"))
    const draw = atWidth(600)
    expect(colors(await draw({ kind: "line", labels: ["a", "b"], series: lines(4) }))).toEqual([
      "var(--kg-mark-iolite)",
      "var(--kg-mark-aquamarine)",
      "var(--kg-mark-amber)",
      "var(--kg-mark-taaffeite)",
    ])
    const w = await draw({ kind: "line", labels: ["a", "b"], series: lines(7) })
    expect(colors(w).filter((c) => c === "var(--kg-mark-iolite)")).toHaveLength(1)
    expect(colors(w).at(-1)).toBe("var(--kg-mark-iolite)")
    expect(texts(w, "legend")[0]).toContain("Others (6)")
    const stacked = await draw({ kind: "stacked", labels: ["a", "b"], series: lines(6) })
    expect(
      new Set(stacked.findAll("path.ktui-chart-mark").map((p) => p.attributes("fill"))).size,
    ).toBe(5)
    expect(texts(stacked, "legend")[0]).toContain("Others (2)")
  })

  it("leaves a gap where a line has no value and starts far from zero when the data does", async () => {
    const w = await atWidth(400)({
      kind: "line",
      labels: ["a", "b", "c", "d"],
      series: [{ data: [980, 990, null, 1000] }],
    })
    expect(w.find(".ktui-chart-line").attributes("d").match(/M/g)).toHaveLength(1)
    expect(w.findAll(".ktui-chart-dot")).toHaveLength(1)
    expect(texts(w, "value-tick")).not.toContain("0")
  })

  it("reads the values under the pointer, by touch and by arrow keys", async () => {
    const w = await atWidth(400)({
      kind: "line",
      title: "Latency (ms)",
      labels: ["a", "b", "c"],
      series: [
        { name: "p50", data: [10, 20, 30] },
        { name: "p95", data: [40, 1500, 60] },
      ],
    })
    point(box(w), "pointermove", 215, 20)
    await nextTick()
    expect(tip(w).text()).toContain("b")
    expect(tip(w).text()).toContain("20 ms")
    expect(tip(w).text()).toContain("1,500 ms")
    expect(tip(w).find(".ktui-chart-tip-on").text()).toContain("p95")
    point(box(w), "pointerleave", 0, 0, { pointerType: "mouse" })
    await nextTick()
    expect(tip(w).exists()).toBe(false)

    point(box(w), "pointerdown", 390, 20)
    point(box(w), "pointerleave", 0, 0, { pointerType: "touch" })
    await nextTick()
    expect(tip(w).text()).toContain("60 ms")
    point({ element: document.body }, "pointerdown", 0, 0)
    await nextTick()
    expect(tip(w).exists()).toBe(false)

    await box(w).trigger("keydown", { key: "ArrowRight" })
    expect(tip(w).text()).toContain("10 ms")
    await box(w).trigger("keydown", { key: "End" })
    expect(tip(w).text()).toContain("30 ms")
    await box(w).trigger("keydown", { key: "Escape" })
    expect(tip(w).exists()).toBe(false)
  })

  it("turns into a table of every value and back", async () => {
    const w = await atWidth(400)({
      kind: "bar",
      labels: ["a", "b"],
      series: [
        { name: "in (GB)", data: [1.5, 2] },
        { name: "out (GB)", data: [3, null] },
      ],
    })
    expect(w.find(".ktui-chart-note").text()).toBe("GB")
    await w.find('[data-test="ktui-chart-switch"]').trigger("click")
    expect(w.findAll("th").map((c) => c.text())).toEqual(["", "in", "out"])
    expect(w.findAll("td").map((c) => c.text())).toEqual(["a", "1.5 GB", "3 GB", "b", "2 GB", "–"])
    await w.find('[data-test="ktui-chart-switch"]').trigger("click")
    expect(w.findAll("path.ktui-chart-mark")).toHaveLength(3)
  })

  it("shares a pie among the four largest parts and the others", async () => {
    const w = await atWidth(400)({
      kind: "pie",
      labels: ["a", "b", "c", "d", "e", "f"],
      series: [{ name: "share", data: [5, 40, 20, 5, 10, 20] }],
    })
    const parts = w.findAll('[data-test="ktui-pie-part"]').map((p) => p.text().replace(/\s+/g, " "))
    expect(parts).toHaveLength(5)
    expect(parts[0]).toContain("b")
    expect(parts[0]).toContain("40%")
    expect(parts[4]).toContain("Others (2)")
    expect(parts[4]).toContain("10%")
  })

  it("draws points, radar rings and signed heat, and says when there is nothing", async () => {
    const draw = atWidth(400)
    const scatter = await draw({
      kind: "scatter",
      series: [
        {
          name: "runs",
          data: [
            [1, 2],
            [3, "x"],
            [4, 8],
          ],
        },
      ],
    })
    expect(scatter.findAll("circle.ktui-chart-mark")).toHaveLength(2)
    const radar = await draw({
      kind: "radar",
      height: 260,
      labels: ["a", "b", "c"],
      series: [{ data: [1, 2, 3] }],
    })
    const svg = radar.find('[data-test="ktui-radar"]')
    expect(svg.attributes("viewBox")).toBe("0 0 300 300")
    expect(radar.find(".ktui-radar-box").element.style.maxWidth).toBe("260px")
    const heat = await draw({
      kind: "heatmap",
      labels: ["a", "b"],
      series: [{ name: "r", data: [-4, 4] }],
    })
    expect(heat.findAll(".ktui-heatmap-cell").map((c) => c.classes("ktui-heatmap-strong"))).toEqual(
      [true, true],
    )
    for (const kind of ["bar", "stacked", "line", "area", "scatter", "pie", "radar", "heatmap"]) {
      const none = await draw({ kind, labels: ["a"], series: [] })
      expect(none.find('[data-test="ktui-chart-empty"]').text(), kind).toBe("No data to draw.")
    }
    const one = await draw({ kind: "line", labels: ["a"], series: [{ data: [7] }] })
    expect(one.findAll(".ktui-chart-dot")).toHaveLength(1)
  })
})
