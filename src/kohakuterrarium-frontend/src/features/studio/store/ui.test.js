/**
 * Studio UI store — hover target (safe-triangle preserved) + per-frame
 * column width persistence.
 */

import { beforeEach, describe, expect, it } from "vitest"
import { createPinia, setActivePinia } from "pinia"

import { useStudioUiStore } from "./ui.js"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear?.()
})

describe("studio ui store — hover target", () => {
  it("clearHoverTarget preserves target while safe-triangle is armed", () => {
    // With a destination registered, clearHoverTarget arms a watcher;
    // the target does NOT clear synchronously — it waits for mouse
    // movement to leave the wedge / destination to be entered.
    const s = useStudioUiStore()
    s.registerHoverDestination({
      getBoundingClientRect: () => ({
        left: 800,
        right: 1100,
        top: 100,
        bottom: 700,
        width: 300,
        height: 600,
      }),
    })
    s.setHoverTarget({ kind: "tool", name: "read" })
    s.clearHoverTarget()
    // Still set — the mousemove listener handles actual clear.
    expect(s.hoverTarget).toEqual({ kind: "tool", name: "read" })
  })
})
