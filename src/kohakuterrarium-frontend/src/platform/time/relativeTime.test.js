// @vitest-environment node
import { describe, expect, it } from "vitest"

import { relativeTime } from "./relativeTime"

const NOW = Date.parse("2026-01-10T12:00:00Z")
const MINUTE = 60000
const at = (minutes, locale = "en") => relativeTime(NOW + minutes * MINUTE, locale, NOW)

describe("relativeTime", () => {
  it("says how long ago or how far ahead a time is", () => {
    expect(at(-5)).toBe("5 min. ago")
    expect(at(120)).toBe("in 2 hr.")
    expect(at(-3 * 1440)).toBe("3 days ago")
  })

  it("says now for less than half a minute and never shows 60 minutes", () => {
    expect(at(-0.3)).toBe("now")
    expect(at(0.3)).toBe("now")
    expect(at(-59.7)).toBe("1 hr. ago")
  })

  it("speaks the language it is given", () => {
    expect(at(-5, "zh-TW")).toBe("5 分鐘前")
    expect(at(-5, "ja")).toBe("5 分前")
    expect(at(-5, "de")).toBe("vor 5 Min.")
  })

  it("takes ISO text and shows nothing for no time", () => {
    expect(relativeTime("2026-01-10T11:00:00Z", "en", NOW)).toBe("1 hr. ago")
    expect(relativeTime("", "en", NOW)).toBe("")
    expect(relativeTime(null, "en", NOW)).toBe("")
    expect(relativeTime("not a time", "en", NOW)).toBe("")
  })
})
