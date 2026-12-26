import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { setPageZoom } from "./pageZoom"
import { useDensity } from "./useDensity"
import { _resetShellKindForTests, shellFor, useShellKind } from "./useShellKind"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

describe("shellFor", () => {
  it.each([
    ["phone upright", true, 390, 844, "touch", 1],
    ["phone on its side", true, 844, 390, "touch", 1],
    ["small tablet upright", true, 744, 1133, "touch", 2],
    ["tablet on its side", true, 1180, 820, "touch", 2],
    ["desktop", false, 1440, 900, "desktop", 1],
    ["low desktop window", false, 1440, 400, "desktop", 1],
    ["narrow desktop window", false, 600, 900, "touch", 1],
  ])("%s", (_name, coarse, width, height, kind, columns) => {
    expect(shellFor({ coarse, width, height })).toEqual({ kind, columns })
  })
})

describe("useShellKind", () => {
  let stored
  let finger

  function resize(width, height) {
    window.innerWidth = width
    window.innerHeight = height
    window.dispatchEvent(new Event("resize"))
  }

  function start(coarse, width, height) {
    finger = { matches: coarse, addEventListener: (_type, call) => (finger.change = call) }
    window.innerWidth = width
    window.innerHeight = height
    _resetShellKindForTests()
    return useShellKind()
  }

  beforeEach(() => {
    _resetUIPrefsForTests()
    stored = new Map()
    vi.stubGlobal("localStorage", {
      getItem: (key) => stored.get(key) ?? null,
      setItem: (key, value) => stored.set(key, value),
      removeItem: (key) => stored.delete(key),
    })
    vi.stubGlobal("matchMedia", () => finger)
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    window.innerWidth = 1400
    window.innerHeight = 800
    setPageZoom(1)
    _resetShellKindForTests()
  })

  it("keeps the phone layout when the phone is turned on its side", () => {
    const { compact } = start(true, 390, 844)
    expect(compact.value).toBe(true)
    resize(844, 390)
    expect(compact.value).toBe(true)
  })

  it("does not take a tablet's keyboard for a lower screen", () => {
    const { compact, columns } = start(true, 1180, 820)
    resize(1180, 420)
    expect([compact.value, columns.value]).toEqual([true, 2])
  })

  it.each([
    ["a tablet", true, 1024, 768, 1.5, "touch", 1, true],
    ["a tablet, a little larger", true, 1024, 768, 1.3, "touch", 2, true],
    ["a desktop window", false, 1280, 900, 2, "touch", 1, false],
    ["a desktop window, a little larger", false, 1280, 900, 1.5, "desktop", 1, false],
    ["a phone made smaller", true, 430, 932, 0.6, "touch", 1, true],
    ["a narrow window made smaller", false, 600, 900, 0.6, "touch", 1, true],
  ])("lays %s out for the room its page has", (...given) => {
    const [, coarse, width, height, zoom, ...expected] = given
    const { kind, columns, phoneSized } = start(coarse, width, height)
    // Which size of the page counts does not change with that size.
    const before = phoneSized.value
    setPageZoom(zoom)
    expect([kind.value, columns.value, phoneSized.value]).toEqual(expected)
    expect(phoneSized.value).toBe(before)
  })

  it.each([
    ["the phone's on a tablet", "compact", true, 1180, 820, "touch", 1, true],
    ["the phone's on a computer", "compact", false, 1440, 900, "touch", 1, true],
    ["the tablet's on a computer", "tablet", false, 1440, 900, "touch", 2, false],
    ["the tablet's in a low window", "tablet", false, 1440, 300, "touch", 2, false],
    ["the tablet's on a phone on its side", "tablet", true, 640, 360, "touch", 2, true],
    ["the tablet's on a phone upright", "tablet", true, 390, 844, "touch", 1, true],
    ["the desktop's on a phone", "desktop", true, 390, 844, "desktop", 1, false],
  ])("gives %s layout where the user chose it", (...given) => {
    const [, layout, coarse, width, height, ...expected] = given
    const { kind, columns, phoneSized, setOverride } = start(coarse, width, height)
    setOverride(layout)
    expect([kind.value, columns.value, phoneSized.value]).toEqual(expected)
  })

  it("has two columns as soon as a turned phone has the room", () => {
    const { columns, setOverride } = start(true, 390, 844)
    setOverride("tablet")
    resize(844, 390)
    expect(columns.value).toBe(2)
    setPageZoom(1.5)
    expect(columns.value).toBe(1)
  })

  it("follows a mouse being plugged in", () => {
    const { kind } = start(true, 1180, 820)
    expect(kind.value).toBe("touch")
    finger.matches = false
    finger.change()
    expect(kind.value).toBe("desktop")
  })

  it("lets the user choose, and remembers it here", () => {
    const { compact, kind, setOverride } = start(true, 390, 844)
    setOverride("desktop")
    expect([compact.value, kind.value]).toEqual([false, "desktop"])
    expect([...stored]).toEqual([["kt.density.override", "desktop"]])
    _resetShellKindForTests()
    expect(useShellKind().compact.value).toBe(false)
    setOverride("auto")
    expect(compact.value).toBe(true)
    expect(stored.size).toBe(0)
  })

  it("tells a finger from a mouse in the phone layout", () => {
    expect(start(true, 390, 844).byFinger.value).toBe(true)
    expect(start(false, 390, 844).byFinger.value).toBe(false)
    const { byFinger, setOverride } = start(true, 1180, 820)
    setOverride("desktop")
    expect(byFinger.value).toBe(false)
  })

  it("still tells wide desktops apart when the desktop is chosen", () => {
    start(false, 1440, 900).setOverride("desktop")
    expect(useDensity().density.value).toBe("expansive")
    resize(1000, 900)
    expect(useDensity().density.value).toBe("regular")
  })
})
