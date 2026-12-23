import { describe, expect, it } from "vitest"

import { isPaste, keyStep, pointAt, wheelNotches } from "./screenInput"

const press = (key, more = {}) => ({ key, getModifierState: () => false, ...more })

describe("pointAt", () => {
  it("maps the drawn picture onto the screen and stays on it", () => {
    const rect = { left: 100, top: 50, width: 640, height: 400 }
    const at = (clientX, clientY) => pointAt({ clientX, clientY }, rect, [1280, 800])
    expect(at(100, 50)).toEqual({ x: 0, y: 0 })
    expect(at(420, 250)).toEqual({ x: 640, y: 400 })
    expect(at(9999, -5)).toEqual({ x: 1279, y: 0 })
  })
})

describe("keyStep", () => {
  it("types characters and presses everything else", () => {
    expect(keyStep(press("é"))).toEqual({ do: "type", text: "é" })
    expect(keyStep(press("A", { shiftKey: true }))).toEqual({ do: "type", text: "A" })
    expect(keyStep(press("Enter"))).toEqual({ do: "key", keys: "enter" })
    expect(keyStep(press("S", { ctrlKey: true, shiftKey: true }))).toEqual({
      do: "key",
      keys: "ctrl+shift+s",
    })
    expect(keyStep(press(" ", { ctrlKey: true })).keys).toBe("ctrl+space")
    expect(keyStep(press("+", { ctrlKey: true })).keys).toBe("ctrl++")
    expect(keyStep(press("Tab", { shiftKey: true })).keys).toBe("shift+tab")
  })

  it("types what AltGr and a Mac's Option make, and takes Command for Ctrl there", () => {
    const altGr = { ctrlKey: true, altKey: true, getModifierState: (name) => name === "AltGraph" }
    expect(keyStep(press("@", altGr))).toEqual({ do: "type", text: "@" })
    expect(keyStep(press("å", { altKey: true }), { mac: true }).text).toBe("å")
    expect(keyStep(press("c", { metaKey: true }), { mac: true }).keys).toBe("ctrl+c")
    expect(keyStep(press("c", { metaKey: true })).keys).toBe("super+c")
  })

  it("leaves input methods, modifiers alone and paste to the text field", () => {
    expect(keyStep(press("Process"))).toBe(null)
    expect(keyStep(press("a", { isComposing: true }))).toBe(null)
    expect(keyStep(press("Control", { ctrlKey: true }))).toBe(null)
    expect(isPaste(press("V", { ctrlKey: true, shiftKey: true }))).toBe(true)
    expect(isPaste(press("v"))).toBe(false)
  })
})

describe("wheelNotches", () => {
  it("adds small movements up and keeps the rest", () => {
    const wheel = wheelNotches()
    const turn = (deltaY, deltaMode = 0) => wheel.add({ deltaX: 0, deltaY, deltaMode })
    expect(turn(60)).toBe(null)
    expect(turn(60)).toEqual({ dx: 0, dy: 1 })
    expect(turn(-120)).toEqual({ dx: 0, dy: -1 })
    expect(wheelNotches().add({ deltaX: 0, deltaY: 3, deltaMode: 1 })).toEqual({ dx: 0, dy: 1 })
  })
})
