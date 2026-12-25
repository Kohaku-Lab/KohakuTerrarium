import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { reactive } from "vue"

const store = reactive({
  sessionId: "s1",
  loaded: true,
  loading: false,
  selectedId: "d1",
  records: {},
  detail: null,
  deliveries: {},
  deliveryFlags: {},
  pendingProposals: {},
  conflict: null,
  select: vi.fn(),
  loadDetail: vi.fn(async () => {}),
  update: vi.fn(async () => ({ ok: true })),
  dismissConflict: vi.fn(),
})
vi.mock("@/features/session/model/useSessionDrives", () => ({
  useSessionDrives: () => ({ store, ensureLoaded: async () => {} }),
}))

import DriveDetailSide from "./DriveDetailSide.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"

const DriveDetail = { name: "DriveDetail", template: "<div />", emits: ["edit"] }
const DriveEditor = {
  name: "DriveEditor",
  template: "<div />",
  props: ["modelValue", "mode", "record", "conflict", "saving"],
  emits: ["update:modelValue", "save", "load-server"],
}

let wrapper
function open() {
  ;({ wrapper } = mountInSession(DriveDetailSide, {
    props: { payload: { driveId: "d1" } },
    stubs: { DriveDetail, DriveEditor },
  }))
  return wrapper
}
afterEach(() => wrapper.unmount())

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  store.selectedId = "d1"
  store.conflict = null
  store.records = { d1: { drive_id: "d1", title: "Ship it", revision: 4 } }
})

describe("DriveDetailSide", () => {
  it("opens the editor on this drive, saves against the edited revision and closes", async () => {
    const wrapper = open()
    await flushPromises()
    await wrapper.getComponent(DriveDetail).vm.$emit("edit")
    const editor = wrapper.getComponent(DriveEditor)
    expect(editor.props()).toMatchObject({ modelValue: true, mode: "edit" })
    expect(editor.props("record").drive_id).toBe("d1")

    editor.vm.$emit("save", { patch: { title: "Ship it now" }, expectedRevision: 4 })
    await flushPromises()
    expect(store.update).toHaveBeenCalledWith("d1", { title: "Ship it now" }, 4)
    expect(editor.props("modelValue")).toBe(false)
  })

  it("keeps the editor open with the server's copy when the drive changed meanwhile", async () => {
    store.update.mockImplementationOnce(async () => {
      store.conflict = { server: { revision: 5 } }
      return { ok: false, conflict: true }
    })
    const wrapper = open()
    await flushPromises()
    await wrapper.getComponent(DriveDetail).vm.$emit("edit")
    const editor = wrapper.getComponent(DriveEditor)
    editor.vm.$emit("save", { patch: {}, expectedRevision: 4 })
    await flushPromises()
    expect(editor.props("modelValue")).toBe(true)
    expect(editor.props("conflict")).toEqual({ server: { revision: 5 } })
    store.dismissConflict.mockClear()
    editor.vm.$emit("load-server")
    expect(store.dismissConflict).toHaveBeenCalledTimes(1)
  })

  it("goes on showing its drive after the store was loaded anew, as when KT starts again", async () => {
    open()
    await flushPromises()
    expect(store.select).not.toHaveBeenCalled()
    Object.assign(store, { loaded: false, selectedId: null })
    await flushPromises()
    expect(store.select).not.toHaveBeenCalled()
    store.loaded = true
    await flushPromises()
    expect(store.select.mock.calls).toEqual([["d1"]])
  })

  it("reads progress and deliveries again on a new revision and while shown, until the drive ends", async () => {
    vi.useFakeTimers()
    try {
      const wrapper = open()
      await flushPromises()
      expect(store.loadDetail).not.toHaveBeenCalled()
      store.records.d1 = { ...store.records.d1, revision: 5 }
      await flushPromises()
      expect(store.loadDetail.mock.calls).toEqual([["d1"]])
      await vi.advanceTimersByTimeAsync(8000)
      expect(store.loadDetail).toHaveBeenCalledTimes(2)

      store.records.d1 = { ...store.records.d1, status: "completed" }
      await vi.advanceTimersByTimeAsync(24000)
      expect(store.loadDetail).toHaveBeenCalledTimes(2)
    } finally {
      vi.useRealTimers()
    }
  })
})
