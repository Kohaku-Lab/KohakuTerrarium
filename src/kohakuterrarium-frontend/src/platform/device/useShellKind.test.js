import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useDensity } from "./useDensity"
import { _resetShellKindForTests, shellFor, useShellKind } from "./useShellKind"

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

  it("shows the phone layout on a wide screen when chosen", () => {
    const { compact, setOverride } = start(false, 1440, 900)
    setOverride("compact")
    expect([compact.value, useDensity().density.value]).toEqual([true, "compact"])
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
