import { flushPromises, mount } from "@vue/test-utils"
import ElementPlus from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import CommandPalette from "./CommandPalette.vue"
import { ElementDialog } from "@/design/dialog/laterDialogs"
import { usePaletteStore } from "@/features/shell/palette/palette"
import { firePaletteOpen } from "@/features/shell/palette/layoutEvents"
import { loadView } from "@/platform/pageVersion/lazyView"

let wrapper
let palette

beforeAll(() => loadView(ElementDialog))
beforeEach(() => {
  setActivePinia(createPinia())
  palette = usePaletteStore()
  wrapper = mount(CommandPalette, { attachTo: document.body, global: { plugins: [ElementPlus] } })
})
afterEach(() => wrapper.unmount())

const input = () => document.querySelector(".command-palette-dialog input")

/** Let the dialog mount and its focus trap finish placing focus. */
async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 60))
}

describe("CommandPalette", () => {
  it("puts the cursor in the search field when opened by the shortcut", async () => {
    firePaletteOpen()
    await settle()
    expect(input()).toBeTruthy()
    expect(document.activeElement).toBe(input())
  })

  it("focuses the field again on a second opening", async () => {
    palette.openPalette()
    await settle()
    palette.closePalette()
    await settle()
    document.body.focus()
    palette.openPalette()
    await settle()
    expect(document.activeElement).toBe(input())
  })

  it("closes with its close button and runs nothing", async () => {
    const handler = vi.fn()
    palette.register({ id: "x", label: "Do it", handler })
    palette.openPalette()
    await settle()
    document.querySelector('[data-test="palette-close"]').click()
    await settle()
    expect(palette.open).toBe(false)
    expect(handler).not.toHaveBeenCalled()
  })
})
