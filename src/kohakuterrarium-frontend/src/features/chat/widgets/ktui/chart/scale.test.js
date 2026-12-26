// @vitest-environment node
import { describe, expect, it } from "vitest"

import { axisFormat, splitUnit, valueFormat, valueScale } from "./scale.js"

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
})
