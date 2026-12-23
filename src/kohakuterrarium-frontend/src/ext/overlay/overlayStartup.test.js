import { afterEach, expect, it, vi } from "vitest"
import {
  registerOverlay,
  clearOverlays,
  loadPlacements,
  hideOverlay,
  isOverlayVisible,
  placements,
  showOverlay,
  selectPet,
  petSelection,
} from "./overlays"
import {
  restoreStartupVisibility,
  applyStartupFallbacks,
  consumeStartupFallback,
  resetStartupChecks,
  visibilityKey,
} from "./overlayStartup"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"
const backend = vi.hoisted(() => ({ values: {} }))
vi.mock("@/platform/api/api", () => ({
  settingsAPI: {
    getUIPrefs: async () => ({ values: backend.values }),
    updateUIPrefs: async (values) => {
      Object.assign(backend.values, values)
      return { values: backend.values }
    },
  },
}))
afterEach(() => {
  clearOverlays()
  resetStartupChecks()
  _resetUIPrefsForTests()
  localStorage.clear()
  backend.values = {}
  vi.useRealTimers()
})
const add = (key, options) =>
  registerOverlay({ key, pkg: "p", id: key, component: { template: "<div />" }, options })
it("selects one pet, preserves hiding across restarts, and scopes choices by host", async () => {
  vi.useFakeTimers()
  loadPlacements("host")
  add("ext:sprite/pet", { startupGroup: "pet", defaultVisible: true })
  add("ext:l2d/pet", { startupGroup: "pet", startupFallback: true, defaultVisible: false })
  applyStartupFallbacks("host")
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  hideOverlay("ext:sprite/pet")
  applyStartupFallbacks("host")
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  await vi.advanceTimersByTimeAsync(1600)
  expect(backend.values[visibilityKey("host")]["ext:sprite/pet"]).toBe(false)
  resetStartupChecks()
  localStorage.clear()
  _resetUIPrefsForTests()
  loadPlacements("host")
  await restoreStartupVisibility("host", () => true)
  add("ext:agents/hud", { defaultVisible: true })
  applyStartupFallbacks("host")
  expect(isOverlayVisible("ext:sprite/pet")).toBe(false)
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  showOverlay("ext:l2d/pet")
  expect(isOverlayVisible("ext:sprite/pet")).toBe(false)
  expect(isOverlayVisible("ext:l2d/pet")).toBe(true)
  showOverlay("ext:sprite/pet")
  expect(isOverlayVisible("ext:sprite/pet")).toBe(true)
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  hideOverlay("ext:sprite/pet")
  selectPet("ext:l2d/pet")
  expect(petSelection()).toEqual({ selected: "ext:l2d/pet", visible: false })
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  applyStartupFallbacks("other")
  expect(consumeStartupFallback("ext:l2d/pet", "other")).toBe(false)
  expect(consumeStartupFallback("ext:l2d/pet", "host")).toBe(false)
  expect(consumeStartupFallback("ext:l2d/pet", "host")).toBe(false)
  hideOverlay("ext:l2d/pet")
  applyStartupFallbacks("host")
  expect(isOverlayVisible("ext:l2d/pet")).toBe(false)
  resetStartupChecks()
  loadPlacements("other")
  await restoreStartupVisibility("host", () => false)
  expect(placements["ext:sprite/pet"]).toBeUndefined()
  expect(petSelection().visible).toBe(true)
  loadPlacements("host")
  expect(petSelection()).toEqual({ selected: "ext:l2d/pet", visible: false })
})

it("migrates multiple visible legacy pets deterministically and never revives an explicitly hidden group", () => {
  loadPlacements("legacy")
  add("ext:sprite/pet", { startupGroup: "pet", defaultVisible: true })
  add("ext:l2d/pet", { startupGroup: "pet", startupFallback: true, defaultVisible: false })
  placements["ext:sprite/pet"] = { visible: true }
  placements["ext:l2d/pet"] = { visible: true }
  applyStartupFallbacks("legacy")
  expect([...overlaysVisible()]).toHaveLength(1)
  hideOverlay(petSelection().selected)
  resetStartupChecks()
  applyStartupFallbacks("legacy")
  expect([...overlaysVisible()]).toHaveLength(0)
})

it.each([
  ["only Live2D hidden", undefined, false, "ext:sprite/pet", true],
  ["only sprite hidden", false, undefined, "ext:sprite/pet", false],
  ["both hidden", false, false, "ext:l2d/pet", false],
  ["explicit Live2D visible", undefined, true, "ext:l2d/pet", true],
  ["explicit sprite visible", true, false, "ext:sprite/pet", true],
  ["new preferences", undefined, undefined, "ext:sprite/pet", true],
])("migrates effective legacy visibility: %s", (_name, sprite, l2d, selected, visible) => {
  loadPlacements("legacy-effective")
  add("ext:sprite/pet", { startupGroup: "pet", defaultVisible: true })
  add("ext:l2d/pet", { startupGroup: "pet", startupFallback: true, defaultVisible: false })
  if (typeof sprite === "boolean") placements["ext:sprite/pet"] = { visible: sprite }
  if (typeof l2d === "boolean") placements["ext:l2d/pet"] = { visible: l2d }
  applyStartupFallbacks("legacy-effective")
  expect(petSelection()).toEqual({ selected, visible })
  expect(overlaysVisible()).toEqual(visible ? [selected] : [])
  loadPlacements("legacy-effective")
  expect(petSelection()).toEqual({ selected, visible })
})

function overlaysVisible() {
  return ["ext:sprite/pet", "ext:l2d/pet"].filter(isOverlayVisible)
}
