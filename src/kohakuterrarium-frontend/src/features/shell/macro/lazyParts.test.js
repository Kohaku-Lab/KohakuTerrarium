import { afterEach, beforeEach, expect, it, vi } from "vitest"

const loaded = vi.hoisted(() => [])
const Nothing = vi.hoisted(() => ({ render: () => null }))
vi.mock("@/features/shell/touch/touchScreen", () => {
  loaded.push("touch")
  return { TouchShell: Nothing, LabTouch: Nothing }
})
vi.mock("@/features/shell/macro/desktopScreen", () => {
  loaded.push("desktop")
  return { DesktopShell: Nothing, LabDesktop: Nothing }
})

import { loadFirstScreen } from "./lazyParts"
import { _resetShellKindForTests } from "@/platform/device/useShellKind"

const width = window.innerWidth
beforeEach(() => {
  localStorage.clear()
  loaded.length = 0
})
afterEach(() => {
  window.innerWidth = width
  _resetShellKindForTests()
})

// Vite reads the real screens before their stand-ins are used.
const READING_MS = 30_000

it(
  "loads the screen of this device and not that of the other kind",
  { timeout: READING_MS },
  async () => {
    for (const [shown, screen] of [
      [390, "touch"],
      [1280, "desktop"],
    ]) {
      window.innerWidth = shown
      _resetShellKindForTests()
      loaded.length = 0
      await loadFirstScreen()
      expect(loaded).toEqual([screen])
    }
  },
)
