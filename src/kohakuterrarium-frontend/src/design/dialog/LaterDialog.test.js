import { flushPromises, mount } from "@vue/test-utils"
import { beforeAll, describe, expect, it } from "vitest"

import "@/design/dialog/elementDialog"
import { ElementDialog } from "@/design/dialog/laterDialogs"
import LaterDialog from "@/design/dialog/LaterDialog.vue"
import DialogFrame from "@/design/DialogFrame.vue"
import { _resetShellKindForTests, useShellKind } from "@/platform/device/useShellKind"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import { loadView } from "@/platform/pageVersion/lazyView"

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 100))
}
const dialog = () => document.querySelector(".el-dialog.mine")

describe("LaterDialog", () => {
  beforeAll(() => loadView(ElementDialog), 60_000)

  it("draws nothing until it opens, then what a dialog draws, and stays after closing", async () => {
    const wrapper = mount(LaterDialog, {
      props: {
        modelValue: false,
        class: "mine",
        title: "Resume",
        "onUpdate:modelValue": (modelValue) => wrapper.setProps({ modelValue }),
      },
      slots: { default: "<input>", footer: "<button>Go</button>" },
      attachTo: document.body,
      global: { stubs: { transition: false } },
    })
    await settle()
    expect(document.querySelector(".el-dialog")).toBe(null)

    await wrapper.setProps({ modelValue: true })
    await settle()
    expect(dialog().textContent).toMatch(/Resume.*Go/s)
    const field = dialog().querySelector("input")
    field.value = "kept"

    dialog().querySelector(".el-dialog__headerbtn").click()
    await settle()
    expect(wrapper.props("modelValue")).toBe(false)

    await wrapper.setProps({ modelValue: true })
    await settle()
    expect(dialog().querySelector("input")).toBe(field)
    wrapper.unmount()
  })
})

describe("DialogFrame", () => {
  it("is closed by Back on a phone, like the dialog it stands in for", async () => {
    useShellKind().setOverride("compact")
    const wrapper = mount(DialogFrame)
    await settle()
    window.history.back()
    await settle()
    expect(wrapper.emitted("close")).toHaveLength(1)
    wrapper.unmount()
    _resetTouchHistoryForTests()
    _resetShellKindForTests()
    window.localStorage.clear()
  })
})
