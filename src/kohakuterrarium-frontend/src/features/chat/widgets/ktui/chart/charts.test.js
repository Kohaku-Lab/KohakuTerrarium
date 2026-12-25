import { mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import UiChart from "@/features/chat/widgets/ktui/chart/UiChart.vue"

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
})
