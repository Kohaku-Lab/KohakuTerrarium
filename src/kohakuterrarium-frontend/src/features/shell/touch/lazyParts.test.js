import { afterEach, beforeEach, expect, it, vi } from "vitest"

const loaded = vi.hoisted(() => [])
vi.mock("@/features/shell/touch/TouchShell.vue", () => {
  loaded.push("shell")
  return { default: { render: () => null } }
})
vi.mock("@/features/lab/touch/LabTouch.vue", () => {
  loaded.push("lab")
  return { default: { render: () => null } }
})

import { loadFirstTouchScreen } from "./lazyParts"
import { _resetShellKindForTests } from "@/platform/device/useShellKind"

const width = window.innerWidth
beforeEach(() => {
  localStorage.clear()
  _resetShellKindForTests()
})
afterEach(() => {
  window.innerWidth = width
  _resetShellKindForTests()
})

it("loads the touch screens for a phone, and nothing for a desktop", async () => {
  window.innerWidth = 1280
  await loadFirstTouchScreen()
  expect(loaded).toEqual([])
  _resetShellKindForTests()
  window.innerWidth = 390
  await loadFirstTouchScreen()
  expect(loaded.sort()).toEqual(["lab", "shell"])
})
