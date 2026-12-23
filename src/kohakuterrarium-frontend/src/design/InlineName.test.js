import { flushPromises, mount } from "@vue/test-utils"
import { afterEach, describe, expect, it, vi } from "vitest"
import { ElMessage } from "element-plus"
import InlineName from "./InlineName.vue"

const wrappers = []
afterEach(() => {
  for (const w of wrappers.splice(0)) w.unmount()
  vi.restoreAllMocks()
  vi.useRealTimers()
})
function setup(rename = vi.fn(), props = {}) {
  const w = mount(InlineName, {
    props: { value: "Original", rename, ...props },
    attachTo: document.body,
  })
  wrappers.push(w)
  return w
}
describe("inline name", () => {
  it("activates deferred names at 100ms but cancels activation on double-click", async () => {
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] })
    const w = setup(vi.fn(), { deferClick: true })
    await w.trigger("click", { detail: 1 })
    await vi.advanceTimersByTimeAsync(99)
    expect(w.emitted("activate")).toBeUndefined()
    await vi.advanceTimersByTimeAsync(1)
    expect(w.emitted("activate")).toHaveLength(1)
    await w.trigger("click", { detail: 1 })
    await w.trigger("click", { detail: 2 })
    await w.trigger("dblclick")
    await vi.advanceTimersByTimeAsync(100)
    expect(w.emitted("activate")).toHaveLength(1)
    expect(w.find("input").exists()).toBe(true)
  })
  it("focuses/selects, ignores IME Enter, cancels Esc, and isolates keys and drag", async () => {
    const rename = vi.fn()
    const w = setup(rename)
    const key = vi.fn()
    w.element.parentElement.addEventListener("keydown", key)
    await w.trigger("dblclick")
    const input = w.get("input")
    const contextMenu = vi.fn()
    w.element.addEventListener("contextmenu", contextMenu)
    const event = new MouseEvent("contextmenu", { bubbles: true, cancelable: true })
    input.element.dispatchEvent(event)
    expect(contextMenu).not.toHaveBeenCalled()
    expect(event.defaultPrevented).toBe(false)
    const keyup = new KeyboardEvent("keyup", { key: " ", bubbles: true, cancelable: true })
    input.element.dispatchEvent(keyup)
    expect(keyup.defaultPrevented).toBe(true)
    expect(document.activeElement).toBe(input.element)
    expect(input.element.selectionStart).toBe(0)
    expect(input.element.selectionEnd).toBe(8)
    await input.setValue("Chinese")
    await input.trigger("keydown", { key: "Enter", isComposing: true })
    expect(rename).not.toHaveBeenCalled()
    expect(w.find("input").exists()).toBe(true)
    const drag = new Event("dragstart", { bubbles: true, cancelable: true })
    input.element.dispatchEvent(drag)
    expect(drag.defaultPrevented).toBe(true)
    await input.trigger("keydown", { key: "Escape" })
    expect(key).not.toHaveBeenCalled()
    expect(w.text()).toBe("Original")
    expect(rename).not.toHaveBeenCalled()
    w.element.parentElement.removeEventListener("keydown", key)
  })
  it("saves once on Enter/blur, closes optimistically, then restores on failure", async () => {
    let reject
    const rename = vi.fn(
      () =>
        new Promise((_, no) => {
          reject = no
        }),
    )
    const error = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
    const w = setup(rename)
    await w.trigger("dblclick")
    await w.get("input").setValue(" New name ")
    const input = w.get("input")
    await input.trigger("keydown", { key: "Enter" })
    await input.trigger("blur")
    expect(rename).toHaveBeenCalledExactlyOnceWith("New name")
    expect(w.find("input").exists()).toBe(false)
    expect(w.text()).toBe("New name")
    await w.trigger("dblclick")
    expect(w.find("input").exists()).toBe(false)
    reject({ response: { data: { detail: "Name taken" } } })
    await flushPromises()
    expect(w.text()).toBe("Original")
    expect(error).toHaveBeenCalledExactlyOnceWith("Name taken")
    rename.mockResolvedValueOnce()
    await w.trigger("dblclick")
    await w.get("input").setValue("Saved")
    await w.get("input").trigger("blur")
    await flushPromises()
    expect(w.text()).toBe("Saved")
  })
  it("shows authoritative canonical or external names when editing ends", async () => {
    let finish
    const w = setup(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
    await w.trigger("dblclick")
    await w.get("input").setValue("submitted")
    await w.get("input").trigger("keydown", { key: "Enter" })
    await w.setProps({ value: "Canonical" })
    finish()
    await flushPromises()
    expect(w.text()).toBe("Canonical")
    await w.trigger("dblclick")
    await w.setProps({ value: "External" })
    await w.get("input").trigger("keydown", { key: "Escape" })
    expect(w.text()).toBe("External")
    await w.trigger("dblclick")
    await w.get("input").setValue("will fail")
    await w.get("input").trigger("keydown", { key: "Enter" })
    await w.setProps({ value: "Latest" })
    finish(false)
    await flushPromises()
    expect(w.text()).toBe("Latest")
  })
  it.each(["", "   ", "Original"])("cancels empty or unchanged %j", async (value) => {
    const rename = vi.fn()
    const w = setup(rename)
    await w.trigger("dblclick")
    await w.get("input").setValue(value)
    await w.get("input").trigger("blur")
    expect(rename).not.toHaveBeenCalled()
    expect(w.text()).toBe("Original")
  })
})
