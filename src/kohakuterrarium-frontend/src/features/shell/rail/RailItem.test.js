import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage, ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import RailContextMenu from "@/features/shell/rail/RailContextMenu.vue"
import RailItem from "@/features/shell/rail/RailItem.vue"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { CHOICE_EVENT } from "@/platform/desktop/nativeMenu"

const liveInstance = {
  id: "conv-1",
  conversation_id: "conv-1",
  config_name: "Sample",
  is_live: true,
  runtime_id: "graph-1",
  status: "running",
}

let wrapper
let endSpy
let detachSpy

beforeEach(() => {
  setActivePinia(createPinia())
  endSpy = vi.spyOn(useConversationsStore(), "endConversation").mockResolvedValue()
  detachSpy = vi.spyOn(useTabsStore(), "detach")
})

afterEach(() => {
  wrapper?.unmount()
  delete window.__TAURI_INTERNALS__
  vi.restoreAllMocks()
})

describe("RailItem endConversation", () => {
  it("renames a live saved title and disables unsaved rename", async () => {
    vi.spyOn(sessionAPI, "setTitle").mockResolvedValue({})
    const instance = { ...liveInstance, saved_name: "run.kohakutr", title: "Old title" }
    useConversationsStore().rows = [instance]
    wrapper = mount(RailItem, { props: { instance: useConversationsStore().rows[0] } })
    await wrapper.get(".kt-text-body").trigger("dblclick")
    expect(wrapper.attributes("draggable")).toBe("false")
    await wrapper.get("input").setValue("New live title")
    await wrapper.get("input").trigger("keydown", { key: "Enter" })
    await flushPromises()
    expect(sessionAPI.setTitle).toHaveBeenCalledExactlyOnceWith("run.kohakutr", "New live title")
    expect(useConversationsStore().rows[0].title).toBe("New live title")
    expect(wrapper.get(".kt-text-body").text()).toBe("New live title")
    wrapper.unmount()
    wrapper = mount(RailItem, { props: { instance: liveInstance } })
    await wrapper.get(".kt-text-body").trigger("dblclick")
    expect(wrapper.find("input").exists()).toBe(false)
  })

  it.each(["confirm", "cancel", "close"])(
    "confirms through ElMessageBox (%s) from the in-page menu",
    async (decision) => {
      const browserConfirm = vi.spyOn(window, "confirm")
      const confirm = vi.spyOn(ElMessageBox, "confirm")
      if (decision === "confirm") {
        confirm.mockResolvedValue("confirm")
        endSpy.mockImplementation(async () => {
          await wrapper.setProps({
            instance: { ...liveInstance, is_live: false, runtime_id: null },
          })
        })
      } else {
        confirm.mockRejectedValue(decision)
      }

      wrapper = mount(RailItem, { props: { instance: liveInstance } })
      await wrapper.trigger("contextmenu")
      wrapper.getComponent(RailContextMenu).vm.$emit("end")
      await flushPromises()

      expect(browserConfirm).not.toHaveBeenCalled()
      expect(confirm).toHaveBeenCalledWith(
        "End this conversation? Its saved history will remain available.",
        "End conversation",
        expect.objectContaining({
          type: "warning",
          confirmButtonText: "End conversation",
          cancelButtonText: "Cancel",
        }),
      )
      if (decision === "confirm") {
        expect(endSpy).toHaveBeenCalledWith(liveInstance)
        expect(detachSpy).toHaveBeenCalledWith("graph-1")
      } else {
        expect(endSpy).not.toHaveBeenCalled()
        expect(detachSpy).not.toHaveBeenCalled()
      }
    },
  )

  it("confirms through ElMessageBox when chosen from the desktop native menu", async () => {
    window.__TAURI_INTERNALS__ = { invoke: vi.fn(async () => true) }
    const confirm = vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")

    wrapper = mount(RailItem, { props: { instance: liveInstance } })
    await wrapper.trigger("contextmenu")
    await flushPromises()
    window.dispatchEvent(new CustomEvent(CHOICE_EVENT, { detail: { id: "end" } }))
    await flushPromises()

    expect(confirm).toHaveBeenCalledTimes(1)
    expect(endSpy).toHaveBeenCalledWith(liveInstance)
    expect(detachSpy).toHaveBeenCalledWith("graph-1")
  })

  it("skips tab detach for a non-live conversation", async () => {
    const savedInstance = { ...liveInstance, is_live: false, runtime_id: null }
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")

    wrapper = mount(RailItem, { props: { instance: savedInstance } })
    await wrapper.trigger("contextmenu")
    wrapper.getComponent(RailContextMenu).vm.$emit("end")
    await flushPromises()

    expect(endSpy).toHaveBeenCalledWith(savedInstance)
    expect(detachSpy).not.toHaveBeenCalled()
  })

  it("surfaces errors through ElMessage without detaching open tabs", async () => {
    vi.spyOn(ElMessageBox, "confirm").mockResolvedValue("confirm")
    vi.spyOn(console, "error").mockImplementation(() => {})
    const browserAlert = vi.spyOn(window, "alert")
    const toastError = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
    endSpy.mockRejectedValue(new Error("boom"))

    wrapper = mount(RailItem, { props: { instance: liveInstance } })
    await wrapper.trigger("contextmenu")
    wrapper.getComponent(RailContextMenu).vm.$emit("end")
    await flushPromises()

    expect(browserAlert).not.toHaveBeenCalled()
    expect(toastError).toHaveBeenCalledWith("Failed to end conversation")
    expect(detachSpy).not.toHaveBeenCalled()
  })
})
