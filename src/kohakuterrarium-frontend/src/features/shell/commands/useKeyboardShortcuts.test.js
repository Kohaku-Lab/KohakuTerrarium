/**
 * Keyboard shortcut composable tests.
 *
 * Vue's composable APIs (onMounted/onUnmounted) need a component
 * context, so we mount a tiny harness component that calls the
 * composable, then dispatch synthetic KeyboardEvents on window.
 */

import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h } from "vue"

import { useKeyboardShortcuts } from "./useKeyboardShortcuts.js"
import { DEFAULT_DESKTOP_ZOOM, useThemeStore } from "@/platform/theme/theme.js"
import { LAYOUT_EVENTS } from "@/features/shell/palette/layoutEvents.js"

const Harness = defineComponent({
  setup() {
    useKeyboardShortcuts()
    return () => h("div")
  },
})

let wrapper
let storage

beforeEach(() => {
  setActivePinia(createPinia())
  storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (key) => (storage.has(key) ? storage.get(key) : null),
    setItem: (key, value) => storage.set(key, String(value)),
    removeItem: (key) => storage.delete(key),
    clear: () => storage.clear(),
  })
})

afterEach(() => {
  vi.unstubAllGlobals()
  if (wrapper) {
    wrapper.unmount()
    wrapper = null
  }
  document.body.innerHTML = ""
})

function mountHarness() {
  wrapper = mount(Harness)
  return wrapper
}

function press(key, modifiers = {}) {
  const e = new KeyboardEvent("keydown", {
    key,
    bubbles: true,
    cancelable: true,
    ctrlKey: modifiers.ctrl ?? false,
    shiftKey: modifiers.shift ?? false,
    metaKey: modifiers.meta ?? false,
  })
  // Allow passing a custom target for "editable focused" tests.
  if (modifiers.target) {
    Object.defineProperty(e, "target", { value: modifiers.target })
  }
  window.dispatchEvent(e)
  return e
}

describe("useKeyboardShortcuts", () => {
  it("leaves a digit, Ctrl with a digit and Ctrl+Shift+L to the page", () => {
    mountHarness()
    expect(press("3").defaultPrevented).toBe(false)
    expect(press("2", { ctrl: true }).defaultPrevented).toBe(false)
    expect(press("L", { ctrl: true, shift: true }).defaultPrevented).toBe(false)
  })

  it("Ctrl+K fires palette:open", () => {
    mountHarness()
    const handler = vi.fn()
    window.addEventListener(LAYOUT_EVENTS.PALETTE_OPEN, handler)
    press("k", { ctrl: true })
    expect(handler).toHaveBeenCalledOnce()
    window.removeEventListener(LAYOUT_EVENTS.PALETTE_OPEN, handler)
  })

  it("Ctrl+Shift+. zooms in globally", () => {
    const theme = useThemeStore()
    mountHarness()
    const before = theme.desktopZoom
    press(".", { ctrl: true, shift: true })
    expect(theme.desktopZoom).toBe(before + 0.05)
  })

  it("Ctrl+Shift+, zooms out globally", () => {
    const theme = useThemeStore()
    theme.setDesktopZoom(1.2)
    mountHarness()
    press(",", { ctrl: true, shift: true })
    expect(theme.desktopZoom).toBe(1.15)
  })

  it("Ctrl+Shift+0 resets zoom globally", () => {
    const theme = useThemeStore()
    theme.setDesktopZoom(1.8)
    mountHarness()
    press("0", { ctrl: true, shift: true })
    expect(theme.desktopZoom).toBe(DEFAULT_DESKTOP_ZOOM)
  })

  it("zoom shortcuts still work when an input is focused", () => {
    const theme = useThemeStore()
    theme.setDesktopZoom(DEFAULT_DESKTOP_ZOOM)
    mountHarness()
    const input = document.createElement("input")
    document.body.appendChild(input)
    press(".", { ctrl: true, shift: true, target: input })
    expect(theme.desktopZoom).toBe(DEFAULT_DESKTOP_ZOOM + 0.05)
  })

  it("Ctrl+K still fires even when an input is focused", () => {
    mountHarness()
    const input = document.createElement("input")
    document.body.appendChild(input)
    const handler = vi.fn()
    window.addEventListener(LAYOUT_EVENTS.PALETTE_OPEN, handler)
    press("k", { ctrl: true, target: input })
    expect(handler).toHaveBeenCalledOnce()
    window.removeEventListener(LAYOUT_EVENTS.PALETTE_OPEN, handler)
  })
})
