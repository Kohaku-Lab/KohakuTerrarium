import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

vi.mock("@/features/session/model/sessionContext", () => ({
  useSessionV2: () => ({ instanceId: ref("inst-1"), openHere: ref(null) }),
}))
vi.mock("@/platform/i18n/sessionTexts", () => ({ useV2T: () => (k) => k }))

import WorkspaceTab from "./WorkspaceTab.vue"

const stubs = {
  FileColumn: { template: "<div data-test='file-column' />" },
  EditorColumn: {
    template: "<div data-test='editor-column' />",
    methods: { openFile() {}, showDiff() {} },
  },
  ChatColumn: { template: "<div data-test='chat-column' />" },
}

let wrapper
beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
})
afterEach(() => wrapper?.unmount())

async function dragGrip(name, rect, toX) {
  const grip = wrapper.find(`[data-test='v2-ws-${name}-grip']`)
  grip.element.parentElement.getBoundingClientRect = () => rect
  await grip.trigger("pointerdown", { pointerId: 1 })
  document.dispatchEvent(
    new PointerEvent("pointermove", { pointerId: 1, clientX: toX, bubbles: true }),
  )
  document.dispatchEvent(new PointerEvent("pointerup", { pointerId: 1, bubbles: true }))
  await flushPromises()
}

/** The Workspace in a window that leaves it `width` pixels. */
async function mountAt(width) {
  const room = vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(width)
  wrapper = mount(WorkspaceTab, { global: { stubs } })
  await flushPromises()
  room.mockRestore()
}

const shown = () =>
  ["file", "editor", "chat"].filter((name) => {
    const column = wrapper.find(`[data-test='${name}-column']`)
    return column.exists() && column.element.style.display !== "none"
  })

describe("WorkspaceTab", () => {
  it("has one column open where three do not fit, and the tree is always one press away", async () => {
    await mountAt(700)
    expect(shown()).toEqual(["file"])
    const files = wrapper.findComponent("[data-test='file-column']")
    files.vm.$emit("open-file", "src/cart.py")
    await flushPromises()
    expect(shown()).toEqual(["editor"])
    await wrapper.find("[data-test='v2-chat-expand']").trigger("click")
    expect(shown()).toEqual(["chat"])
    await wrapper.find("[data-test='v2-files-expand']").trigger("click")
    expect(shown()).toEqual(["file"])
    // What is open side by side is remembered as it was.
    expect(localStorage.getItem("kt.v2.ws.inst-1.chat")).toBe(null)
    wrapper.unmount()
    await mountAt(1000)
    expect(shown()).toEqual(["file", "editor", "chat"])
  })

  it("resizes the file column and the chat column by their grips and keeps the widths for every session", async () => {
    wrapper = mount(WorkspaceTab, { global: { stubs } })
    const files = () => wrapper.find("[data-test='v2-ws-files']")
    const chat = () => wrapper.find("[data-test='v2-ws-chat']")
    expect(files().attributes("style")).toContain("width: 256px")
    expect(chat().attributes("style")).toContain("width: 416px")
    await dragGrip("files", { left: 0, right: 256 }, 340)
    expect(files().attributes("style")).toContain("width: 340px")
    await dragGrip("chat", { left: 900, right: 1316 }, 800)
    expect(chat().attributes("style")).toContain("width: 516px")
    expect(localStorage.getItem("kt.v2.ws.filesWidth")).toBe("340")
    expect(localStorage.getItem("kt.v2.ws.chatWidth")).toBe("516")
    await wrapper.find("[data-test='v2-ws-chat-grip']").trigger("dblclick")
    expect(chat().attributes("style")).toContain("width: 416px")
  })

  it("collapses files and chat per session and drops their grips while collapsed", async () => {
    localStorage.setItem("kt.v2.ws.inst-1.chat", "0")
    wrapper = mount(WorkspaceTab, { global: { stubs } })
    expect(wrapper.find("[data-test='v2-ws-chat']").exists()).toBe(false)
    expect(wrapper.find("[data-test='v2-ws-chat-grip']").exists()).toBe(false)
    await wrapper.find("[data-test='v2-chat-expand']").trigger("click")
    expect(wrapper.find("[data-test='v2-ws-chat-grip']").exists()).toBe(true)
    expect(localStorage.getItem("kt.v2.ws.inst-1.chat")).toBe("1")
  })
})
