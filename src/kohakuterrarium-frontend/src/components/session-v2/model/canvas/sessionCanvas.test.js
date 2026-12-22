import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, reactive, ref } from "vue"

vi.mock("@/utils/pearlsApi", () => ({ pearlsAPI: { list: vi.fn() } }))

import { provideSessionCanvas } from "./sessionCanvas.js"
import { createSessionV2, provideSessionV2 } from "@/components/session-v2/model/sessionContext"
import { pearlsAPI } from "@/utils/pearlsApi"

const pearl = (id, count = 1) => ({
  pearl_id: id,
  kind: "page",
  title: id,
  versions: Array.from({ length: count }, (_, i) => ({
    version_id: `${id}-v${i + 1}`,
    ids: [`${id}-v${i + 1}`],
    number: i + 1,
    made_at: count,
  })),
})

let listed
let wrapper
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.useFakeTimers()
  listed = {}
  pearlsAPI.list.mockReset()
  pearlsAPI.list.mockImplementation(async ({ creature }) => ({
    recorded: true,
    pearls: listed[creature] || [],
  }))
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

async function open({ phone = false, creatures = [{ name: "lead", creature_id: "c1" }] } = {}) {
  const chat = reactive({
    _rootSourceName: "lead",
    activeTab: "root",
    runningJobs: {},
    messagesByTab: {},
    _historyLoaded: true,
    pearlRevisionByTab: {},
    branchViewByTab: {},
    _browsedBranchByTab: {},
  })
  const instance = ref({ id: "g1", creatures })
  let ctx, canvas
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(createSessionV2({ instance, instanceId: ref("g1"), chat }))
      canvas = provideSessionCanvas(ctx, { phone: ref(phone) })
      return () => null
    },
  })
  wrapper = mount(Host)
  await flushPromises()
  const made = async (tab = "root") => {
    chat.pearlRevisionByTab[tab] = (chat.pearlRevisionByTab[tab] || 0) + 1
    await flushPromises()
    vi.advanceTimersByTime(200)
    await flushPromises()
  }
  return { ctx, canvas, chat, instance, made }
}

describe("session canvas", () => {
  it("opens for the first pearl only, and only while the side is free", async () => {
    const { ctx, canvas, made } = await open()
    expect(ctx.side.value).toBe(null)
    listed.c1 = [pearl("w1")]
    await made()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:lead:w1")

    ctx.closeSide()
    listed.c1 = [pearl("w1"), pearl("w2", 2)]
    await made()
    expect(canvas.entries.value).toHaveLength(2)
    expect(ctx.side.value).toBe(null)
  })

  it("stays closed on a phone, over another side view, and for pearls made earlier", async () => {
    const phone = await open({ phone: true })
    listed.c1 = [pearl("w1")]
    await phone.made()
    expect(phone.ctx.side.value).toBe(null)
    wrapper.unmount()

    setActivePinia(createPinia())
    localStorage.clear()
    const earlier = await open()
    expect(earlier.canvas.entries.value).toHaveLength(1)
    expect(earlier.ctx.side.value).toBe(null)
    wrapper.unmount()

    setActivePinia(createPinia())
    localStorage.clear()
    listed = {}
    const busy = await open()
    busy.ctx.openSide("file", { path: "a.py" })
    listed.c1 = [pearl("w1")]
    await busy.made()
    expect(busy.ctx.side.value.kind).toBe("file")
  })

  it("comes back after a reload at the pearl and version that were open", async () => {
    listed.c1 = [pearl("w1", 3), pearl("w2", 9)]
    const before = await open()
    before.canvas.show("pearl:lead:w1", "w1-v2")
    await flushPromises()
    wrapper.unmount()

    setActivePinia(createPinia())
    const after = await open()
    expect(after.ctx.side.value?.kind).toBe("canvas")
    expect(after.canvas.active.value.key).toBe("pearl:lead:w1")
    expect(after.canvas.version.value.number).toBe(2)
  })

  it("follows new versions unless an earlier one was chosen", async () => {
    listed.c1 = [pearl("w1", 2)]
    const { canvas, made } = await open()
    canvas.select("pearl:lead:w1", "w1-v2")
    listed.c1 = [pearl("w1", 3)]
    await made()
    expect(canvas.version.value.number).toBe(3)
    canvas.select("pearl:lead:w1", "w1-v1")
    listed.c1 = [pearl("w1", 4)]
    await made()
    expect(canvas.version.value.number).toBe(1)
  })

  it("reads each creature's list for the branch on view, and offers no restore while browsing", async () => {
    listed.c1 = [pearl("w1", 2)]
    const { canvas, chat, instance, made } = await open({
      creatures: [
        { name: "lead", creature_id: "c1" },
        { name: "worker", creature_id: "c2" },
      ],
    })
    expect(pearlsAPI.list.mock.calls).toEqual([
      [{ session: "g1", creature: "c1" }, null],
      [{ session: "g1", creature: "c2" }, null],
    ])
    const [{ pearl: shown }] = canvas.entries.value
    expect(canvas.canRestore(shown)).toBe(true)

    chat._browsedBranchByTab.root = true
    chat.branchViewByTab.root = { 1: 1 }
    await made()
    expect(pearlsAPI.list).toHaveBeenCalledTimes(3)
    expect(pearlsAPI.list).toHaveBeenLastCalledWith({ session: "g1", creature: "c1" }, { 1: 1 })
    expect(canvas.canRestore(shown)).toBe(false)

    chat._browsedBranchByTab.root = false
    instance.value = { ...instance.value, state: "paused" }
    expect(canvas.canRestore(shown)).toBe(false)
  })

  it("shows a block the user pins", async () => {
    listed.c1 = [pearl("w1")]
    const { ctx, canvas } = await open()
    canvas.locals.pinBlock({ content: "print(1)", lang: "py" })
    await flushPromises()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.local.content).toBe("print(1)")
  })
})
