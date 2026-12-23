import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/navigation/useBackClose", () => ({ useBackClose: vi.fn() }))
vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))

import AttachSheet from "./AttachSheet.vue"

const open = (props) => mount(AttachSheet, { props, global: { stubs: { teleport: true } } })

beforeEach(() => setActivePinia(createPinia()))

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
