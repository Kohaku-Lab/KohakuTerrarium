import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { _resetSoftKeyboardForTests, useSoftKeyboard } from "./useSoftKeyboard"

/** As the screen measures it; the property divides it by the size of the page. */
const covered = () =>
  document.documentElement.style.getPropertyValue("--kt-keyboard").match(/^calc\((\d+px) \//)[1]
let field
let view

function screen(page, visible = page) {
  window.innerHeight = page
  view.height = visible
  window.dispatchEvent(new Event("resize"))
}

beforeEach(() => {
  view = Object.assign(new EventTarget(), { height: 800, scale: 1, offsetTop: 0 })
  vi.stubGlobal("visualViewport", view)
  vi.stubGlobal("matchMedia", () => ({ matches: true }))
  vi.stubGlobal("scrollTo", vi.fn())
  document.documentElement.scrollIntoView = () => (view.offsetTop = 0)
  window.innerWidth = 390
  window.innerHeight = 800
  document.body.innerHTML = "<textarea></textarea><input type='checkbox'>"
  field = document.querySelector("textarea")
})
afterEach(() => {
  _resetSoftKeyboardForTests()
  delete window.KohakuBridge
  vi.unstubAllGlobals()
  document.body.innerHTML = ""
})

describe("useSoftKeyboard", () => {
  it("makes no room when the page itself got lower (Chrome on Android)", () => {
    const { isOpen } = useSoftKeyboard()
    field.focus()
    screen(500)
    expect([isOpen.value, covered()]).toEqual([true, "0px"])
    screen(800)
    expect(isOpen.value).toBe(false)
  })

  it("does not take a window of Windows that was made lower for one with a keyboard", () => {
    vi.spyOn(navigator, "platform", "get").mockReturnValue("Win32")
    const outer = vi.spyOn(window, "outerHeight", "get").mockReturnValue(900)
    const { isOpen } = useSoftKeyboard()
    field.focus()
    outer.mockReturnValue(600)
    screen(500)
    expect(isOpen.value).toBe(false)
    screen(500, 250)
    expect(isOpen.value).toBe(true)
    vi.restoreAllMocks()
  })

  it("ends the focus of a field at a tap beside it once its keyboard was put away, and not before", () => {
    useSoftKeyboard()
    const tap = (el) => el.dispatchEvent(new Event("pointerdown", { bubbles: true }))
    field.focus()
    tap(document.body)
    screen(500)
    tap(document.body)
    expect(document.activeElement).toBe(field)
    screen(800)
    tap(field)
    expect(document.activeElement).toBe(field)
    tap(document.body)
    expect(document.activeElement).not.toBe(field)

    field.focus()
    screen(500)
    screen(800)
    screen(500)
    tap(document.body)
    expect(document.activeElement).toBe(field)
  })

  it("makes room for a keyboard laid over the page (Safari)", () => {
    const { isOpen } = useSoftKeyboard()
    field.focus()
    view.offsetTop = 120
    screen(800, 480)
    expect([isOpen.value, covered()]).toEqual([true, "320px"])
    expect(window.scrollTo).toHaveBeenCalledWith(0, 0)
    expect(view.offsetTop).toBe(0)
    // What a tap beside the field hits must not move before the keyboard is gone.
    field.blur()
    expect([isOpen.value, covered()]).toEqual([true, "320px"])
    screen(800)
    expect([isOpen.value, covered()]).toEqual([false, "0px"])
    screen(800, 480)
    expect([isOpen.value, covered()]).toEqual([false, "0px"])
  })

  it("does not take a pinch, a browser bar, a rotation or a checkbox for a keyboard", () => {
    const { isOpen } = useSoftKeyboard()
    field.focus()
    view.scale = 2
    screen(800, 400)
    expect([isOpen.value, covered()]).toEqual([false, "0px"])
    view.scale = 1
    screen(720)
    expect(isOpen.value).toBe(false)
    window.innerWidth = 844
    screen(390)
    expect(isOpen.value).toBe(false)
    document.querySelector("input").focus()
    screen(390, 100)
    expect(isOpen.value).toBe(false)
  })

  it("takes the Android app's word for open and closed", () => {
    let report
    window.KohakuBridge = { addKeyboardListener: (call) => (report = call) }
    const { isOpen } = useSoftKeyboard()
    report(true, 300)
    expect(isOpen.value).toBe(true)
    screen(800)
    expect(isOpen.value).toBe(true)
    report(false, 0)
    expect(isOpen.value).toBe(false)
  })
})
