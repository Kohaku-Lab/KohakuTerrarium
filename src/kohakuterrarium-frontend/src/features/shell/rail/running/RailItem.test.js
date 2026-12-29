import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage, ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import "@/design/dialog/elementQuestions"
import RailContextMenu from "@/features/shell/rail/running/RailContextMenu.vue"
import RailItem from "@/features/shell/rail/running/RailItem.vue"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import { runtimeGraphAPI, sessionAPI } from "@/platform/api/api"
import { CHOICE_EVENT } from "@/platform/desktop/nativeMenu"

const liveInstance = {
  id: "conv-1",
  conversation_id: "conv-1",
  config_name: "Sample",
  is_live: true,
  runtime_id: "graph-1",
  status: "running",
}

const graphOf = (id, creature) => ({ graph_id: id, creatures: [{ running: true, ...creature }] })

let wrapper
let endSpy
let detachSpy
let snapshot

beforeEach(() => {
  setActivePinia(createPinia())
  endSpy = vi.spyOn(useConversationsStore(), "endConversation").mockResolvedValue()
  detachSpy = vi.spyOn(useTabsStore(), "detach")
  snapshot = vi
    .spyOn(runtimeGraphAPI, "snapshot")
    .mockResolvedValue({ graphs: [graphOf("graph-1", { is_processing: true })] })
})

afterEach(() => {
  wrapper?.unmount()
  delete window.__TAURI_INTERNALS__
  vi.restoreAllMocks()
})

it.each([
  [0, "chat"],
  [1, "inspector"],
])("its button %i opens the tab of the %s, and closes it again", async (which, surface) => {
  useConversationsStore().rows = [liveInstance]
  wrapper = mount(RailItem, { props: { instance: liveInstance } })
  const opened = () => !!useTabsStore().surfaceTabsForTarget("graph-1")[surface]
  for (const now of [true, false]) {
    await wrapper.findAll(".rail-item__surface")[which].trigger("click")
    await flushPromises()
    expect(opened()).toBe(now)
  }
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
        "A creature is still working. End this session anyway? You can continue it later from History.",
        "End session",
        expect.objectContaining({
          type: "warning",
          confirmButtonText: "End session",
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

  it.each([
    ["a turn", { is_processing: true }, true],
    ["a command in the background", { helpers: { subagents: 0, commands: 1 } }, true],
    ["nothing", {}, false],
  ])("asks before the end only while a creature works: %s", async (_, creature, asks) => {
    const confirm = vi.spyOn(ElMessageBox, "confirm").mockRejectedValue("cancel")
    // One that works in another session is not asked about.
    const graphs = [graphOf("graph-1", creature), graphOf("other", { is_processing: true })]
    snapshot.mockResolvedValue({ graphs })
    wrapper = mount(RailItem, { props: { instance: liveInstance } })
    await wrapper.trigger("contextmenu")
    wrapper.getComponent(RailContextMenu).vm.$emit("end")
    await flushPromises()
    expect(confirm).toHaveBeenCalledTimes(asks ? 1 : 0)
    expect(endSpy).toHaveBeenCalledTimes(asks ? 0 : 1)
  })

  it("does not count the time in which the model's service was waited for", async () => {
    vi.useFakeTimers({ toFake: ["Date", "setInterval", "clearInterval"] })
    try {
      const at = (minute) => new Date(2031, 4, 6, 12, minute).toISOString()
      vi.setSystemTime(new Date(at(30)))
      const turn = { state: "running", started_at: at(0), now: at(30) }
      const show = (more) => ({
        instance: { ...liveInstance, _receivedAt: Date.now(), turn: { ...turn, ...more } },
      })
      wrapper = mount(RailItem, { props: show({ waits_since: at(12), waited_s: 600 }) })
      expect(wrapper.text()).toContain("2:00")
      vi.advanceTimersByTime(60_000)
      await flushPromises()
      expect(wrapper.text()).toContain("2:00")
      await wrapper.setProps(show({ now: at(31), waits_since: null, waited_s: 1740 }))
      expect(wrapper.text()).toContain("2:00")
      vi.advanceTimersByTime(5_000)
      await flushPromises()
      expect(wrapper.text()).toContain("2:05")
    } finally {
      vi.useRealTimers()
    }
  })

  it("confirms through ElMessageBox when chosen from the desktop native menu", async () => {
    const shell = { surface: "desktop", protocol: 1, platform: "windows", contextMenus: true }
    window.__TAURI_INTERNALS__ = {
      invoke: vi.fn(async (name) => name !== "get_desktop_capabilities" || shell),
    }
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
    expect(toastError).toHaveBeenCalledWith("Failed to end the session")
    expect(detachSpy).not.toHaveBeenCalled()
  })
})
