import { describe, expect, it } from "vitest"

import { barPath, spreadLabels } from "./geometry.js"
import { axisFormat, fitText, splitUnit, textWidth, valueFormat, valueScale } from "./scale.js"

describe("chart scales", () => {
  it.each([
    [[3, 5], {}, [0, 2, 4, 6]],
    [[0.12, 0.31], {}, [0, 0.1, 0.2, 0.3, 0.4]],
    [[-30, 80], {}, [-50, 0, 50, 100]],
    [[-5, -1], {}, [-6, -4, -2, 0]],
    [[1], {}, [0, 1]],
    [[0, 0], {}, [0, 1]],
    [[], {}, [0, 1]],
    [[980, 1000], { fromData: true }, [980, 985, 990, 995, 1000]],
    [[10, 1000], { fromData: true }, [0, 500, 1000]],
  ])("puts %j on round steps", (values, options, ticks) => {
    expect(valueScale(values, options).ticks).toEqual(ticks)
  })

  it("covers every value for many sizes", () => {
    for (const top of [0.0007, 0.9, 7, 99, 1234, 5.6e7, 1e12]) {
      const { low, high, ticks } = valueScale([top, -top / 3])
      expect(low).toBeLessThanOrEqual(-top / 3)
      expect(high).toBeGreaterThanOrEqual(top)
      expect(ticks.length).toBeLessThanOrEqual(9)
    }
  })

  it("writes axis numbers in one style and single values in full", () => {
    const write = (values, unit = "") => {
      const scale = valueScale(values)
      return scale.ticks.map(axisFormat(scale, unit, "en"))
    }
    expect(write([0.12, 0.31])).toEqual(["0.0", "0.1", "0.2", "0.3", "0.4"])
    expect(write([2_400_000])).toEqual(["0", "1M", "2M", "3M"])
    expect(write([80], "%").at(-1)).toMatch(/^\d+%$/)
    expect(write([60], "$").at(-1)).toMatch(/^\$\d+$/)
    expect(write([60], "ms").at(-1)).toMatch(/^\d+$/)
    expect(valueFormat("ms", "en")(1234.567)).toBe("1,234.57 ms")
    expect(valueFormat("$", "en")(-3)).toBe("-$3")
    expect(valueFormat("", "de")(1234567)).toBe("1.234.567")
    expect(valueFormat("", "en")(null)).toBe("–")
  })

  it("takes units, and only units, out of a name", () => {
    expect(splitUnit("Latency (ms)")).toEqual({ name: "Latency", unit: "ms" })
    expect(splitUnit("費用（元）")).toEqual({ name: "費用", unit: "元" })
    expect(splitUnit("speed (tok/s)")).toEqual({ name: "speed", unit: "tok/s" })
    expect(splitUnit("Sales (2025)")).toEqual({ name: "Sales (2025)", unit: "" })
    expect(splitUnit("Alice (admin)")).toEqual({ name: "Alice (admin)", unit: "" })
  })

  it("cuts long text to its room", () => {
    expect(fitText("short", 100)).toBe("short")
    const cut = fitText("a rather long name of a thing", 80)
    expect(cut.endsWith("…")).toBe(true)
    expect(textWidth(cut)).toBeLessThanOrEqual(80)
  })
})

describe("chart shapes", () => {
  it("rounds only the far end of a bar, in both directions", () => {
    expect(barPath({ at: 0, size: 10, from: 100, to: 40 })).toBe(
      "M0,100L0,44Q0,40 4,40L6,40Q10,40 10,44L10,100Z",
    )
    expect(barPath({ at: 0, size: 10, from: 0, to: 50, flat: true })).toBe(
      "M0,0L46,0Q50,0 50,4L50,6Q50,10 46,10L0,10Z",
    )
    expect(barPath({ at: 0, size: 10, from: 9, to: 3, round: false })).toBe("M0,9L0,3L10,3L10,9Z")
  })

  it("keeps labels apart, or gives up when they would leave their line", () => {
    const options = { gap: 14, low: 0, high: 200, reach: 9 }
    expect(spreadLabels([100, 20], options)).toEqual([100, 20])
    const [a, b] = spreadLabels([100, 92], options)
    expect(a - b).toBeGreaterThanOrEqual(14)
    expect(spreadLabels([50, 50, 50, 50], options)).toBe(null)
  })
})
