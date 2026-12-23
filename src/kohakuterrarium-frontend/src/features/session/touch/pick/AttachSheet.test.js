import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/navigation/useBackClose", () => ({ useBackClose: vi.fn() }))
vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))

import { _resetShellKindForTests } from "@/platform/device/useShellKind"
import AttachSheet from "./AttachSheet.vue"

const open = (props) => mount(AttachSheet, { props, global: { stubs: { teleport: true } } })

function use(pointer) {
  vi.stubGlobal("matchMedia", () => ({ matches: pointer === "finger", addEventListener() {} }))
  _resetShellKindForTests()
}

beforeEach(() => {
  setActivePinia(createPinia())
  use("finger")
})
afterEach(() => vi.unstubAllGlobals())

describe("the attach sheet", () => {
  it.each([
    ["camera", "image", false],
    ["image", "image", true],
    ["file", "file", true],
  ])("opens the %s chooser and gives what was chosen", async (id, kind, several) => {
    const w = open()
    const input = w.find(`[data-test='attach-input-${id}']`)
    const opened = vi.spyOn(input.element, "click").mockImplementation(() => {})
    await w.find(`[data-test='attach-${id}']`).trigger("click")
    expect(opened).toHaveBeenCalledTimes(1)
    expect(input.element.multiple).toBe(several)
    expect(input.attributes("capture")).toBe(id === "camera" ? "environment" : undefined)

    const file = new File(["x"], "a")
    Object.defineProperty(input.element, "files", { value: [file], configurable: true })
    await input.trigger("change")
    expect(w.emitted("files")).toEqual([[[file], kind]])
  })

  it("offers a photo only to a finger; a computer has no camera to open", () => {
    use("mouse")
    const w = open()
    expect(w.find("[data-test='attach-camera']").exists()).toBe(false)
    expect(w.find("[data-test='attach-image']").exists()).toBe(true)
  })

  it("emits nothing when the chooser is left without a choice", async () => {
    const w = open()
    await w.find("[data-test='attach-input-file']").trigger("change")
    expect(w.emitted("files")).toBeUndefined()
  })

  it("offers a command only where one can be written", async () => {
    expect(open().find("[data-test='attach-command']").exists()).toBe(false)
    const w = open({ commands: true })
    await w.find("[data-test='attach-command']").trigger("click")
    expect(w.emitted("command")).toHaveLength(1)
  })
})
