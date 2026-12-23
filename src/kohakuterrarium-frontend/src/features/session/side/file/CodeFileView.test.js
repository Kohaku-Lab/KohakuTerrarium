import { mount } from "@vue/test-utils"
import { describe, expect, it } from "vitest"

import CodeFileView from "./CodeFileView.vue"

const text = "one\ntwo\nthree\nfour"
const open = (props) => mount(CodeFileView, { props: { text, ...props } })
const press = async (el, type, extra = {}) => {
  const event = new MouseEvent(type, { bubbles: true, clientY: extra.y || 0 })
  Object.defineProperty(event, "pointerType", { value: extra.pointerType || "mouse" })
  el.dispatchEvent(event)
  await Promise.resolve()
}

describe("choosing lines", () => {
  it("takes the lines between press and release, whichever comes first", async () => {
    const w = open({ picking: true, wrap: true })
    const row = (n) => w.find(`[data-line='${n}'] code`).element
    await press(row(3), "pointerdown")
    await press(row(2), "pointermove")
    expect(w.findAll(".kt-file-code__row--marked").map((el) => el.attributes("data-line"))).toEqual(
      ["2", "3"],
    )
    await press(row(2), "pointerup")
    expect(w.emitted("pick")).toEqual([[{ from: 2, to: 3 }]])
    expect(w.find(".kt-file-code__row--marked").exists()).toBe(false)
  })

  it("finds the line by its height where lines are not wrapped", async () => {
    const w = open({ picking: true })
    const el = w.find("[data-test='file-code']").element
    await press(el, "pointerdown", { y: 10 + 20 + 5 })
    await press(el, "pointerup", { y: 10 + 20 * 99 })
    expect(w.emitted("pick")).toEqual([[{ from: 2, to: 4 }]])
  })

  it("lets a finger scroll and leaves the file alone while nobody asks", async () => {
    const w = open({ picking: true, wrap: true })
    const row = w.find("[data-line='2'] code").element
    await press(row, "pointerdown", { pointerType: "touch" })
    await press(w.element, "pointercancel", { pointerType: "touch" })
    await press(row, "pointerup", { pointerType: "touch" })
    await w.setProps({ picking: false })
    await press(row, "pointerdown")
    await press(row, "pointerup")
    expect(w.emitted("pick")).toBeUndefined()
  })
})
