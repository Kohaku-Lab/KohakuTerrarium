import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

vi.mock("@/features/canvas/store/pearlsApi", () => ({
  pearlsAPI: { session: vi.fn(), list: vi.fn(), make: vi.fn(), failed: vi.fn() },
}))

import { usePearlHost } from "@/features/canvas/cards/pearlHost"
import { useCodePin } from "@/features/markdown/code/codePin"
import { provideSessionCanvas } from "./sessionCanvas.js"
import CanvasMiniWidget from "@/features/session/dock/widgets/CanvasMiniWidget.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { useWantedPearl } from "@/features/canvas/store/wantedPearl"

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
  pearlsAPI.session.mockReset()
  pearlsAPI.session.mockImplementation(async () =>
    Object.fromEntries(
      ["c1", "c2"].map((id) => [id, { recorded: true, pearls: listed[id] || [] }]),
    ),
  )
  pearlsAPI.list.mockImplementation(async ({ creature }) => ({
    recorded: true,
    pearls: listed[creature] || [],
  }))
})
afterEach(() => {
  wrapper?.unmount()
  vi.useRealTimers()
})

async function open({
  phone = false,
  creatures = [{ name: "lead", creature_id: "c1" }],
  loaded = true,
} = {}) {
  const chat = reactive({
    _rootSourceName: "lead",
    activeTab: "root",
    runningJobs: {},
    messagesByTab: {},
    _historyLoaded: loaded,
    pearlRevisionByTab: {},
    pearlVersionsHeard: {},
    branchViewByTab: {},
    _browsedBranchByTab: {},
    toolDraftByTab: {},
    toolDraftForTab: (tab) => chat.toolDraftByTab[tab] || null,
    dropToolDraft: (tab) => delete chat.toolDraftByTab[tab],
  })
  const instance = ref({ id: "g1", creatures })
  let ctx, canvas, pin, host
  const Pin = { setup: () => ((pin = useCodePin()), (host = usePearlHost()), () => null) }
  const Host = defineComponent({
    setup() {
      ctx = provideSessionV2(createSessionV2({ instance, instanceId: ref("g1"), chat }))
      canvas = provideSessionCanvas(ctx, { phone: ref(phone) })
      return () => h("div", [h(Pin), h(CanvasMiniWidget)])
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
  return { ctx, canvas, chat, instance, made, pin, host }
}

describe("session canvas", () => {
  it("reads the lists once at the opening, after the conversation", async () => {
    const { chat } = await open({ loaded: false })
    // The conversation that is shown says that its pearls may have changed.
    chat.pearlRevisionByTab.root = 1
    await flushPromises()
    expect(pearlsAPI.list).not.toHaveBeenCalled()
    chat._historyLoaded = true
    await flushPromises()
    await vi.advanceTimersByTimeAsync(5000)
    expect(pearlsAPI.list).toHaveBeenCalledOnce()
  })

  it("reads the lists although the conversation does not come", async () => {
    listed = { c1: [pearl("w1")] }
    const { canvas } = await open({ loaded: false })
    await vi.advanceTimersByTimeAsync(5000)
    expect(canvas.entries.value.map((entry) => entry.key)).toContain("pearl:lead:w1")
  })

  it("shows the pearl chosen elsewhere once its lists are there, on a phone too", async () => {
    const creatures = [
      { name: "lead", creature_id: "c1" },
      { name: "scout", creature_id: "c2" },
    ]
    listed = { c1: [pearl("img"), pearl("w1")], c2: [pearl("img")] }
    const wanted = useWantedPearl()
    wanted.want("g1", { pearlId: "img", creature: "scout" })
    wanted.want("g2", { pearlId: "w1", creature: "lead" })
    const { ctx, canvas } = await open({ phone: true, creatures })
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:scout:img")
    expect(Object.keys(wanted.bySession)).toEqual(["g2"])

    wanted.want("g1", { pearlId: "w1", creature: "renamed" })
    await flushPromises()
    expect(canvas.active.value.key).toBe("pearl:lead:w1")
    wanted.want("g1", { pearlId: "gone", creature: "lead" })
    await flushPromises()
    expect(canvas.active.value.key).toBe("pearl:lead:w1")
    expect(Object.keys(wanted.bySession)).toEqual(["g2"])
  })

  it("tells what fails in a page of the conversation, as long as it shows its newest messages", async () => {
    pearlsAPI.failed.mockResolvedValue(true)
    const { chat, host } = await open()
    let digest = "one"
    const errors = host.errorsOf(
      () => "root",
      "w1",
      () => digest,
    )
    const fail = async () => {
      errors.failed({ message: "x", line: 1, sent: false })
      await vi.advanceTimersByTimeAsync(400)
      return pearlsAPI.failed.mock.calls
    }
    const told = [{ session: "g1", creature: "c1" }, "w1", "latest", [{ message: "x", line: 1 }]]
    expect(await fail()).toEqual([told])
    expect(errors.told()).toBe(true)
    digest = "two"
    expect(errors.told()).toBe(false)
    chat._browsedBranchByTab.root = true
    expect(await fail()).toHaveLength(1)
    chat._browsedBranchByTab = {}
    expect(await fail()).toEqual([told, told])
  })

  it("shows each new pearl when it is made, but over nothing the user changes or answers", async () => {
    const { ctx, canvas, made } = await open()
    expect(ctx.side.value).toBe(null)
    listed.c1 = [pearl("w1")]
    await made()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:lead:w1")

    ctx.closeSide()
    listed.c1 = [pearl("w1"), pearl("w2", 2)]
    await made()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:lead:w2")

    // A new version of an earlier one is not a new pearl.
    listed.c1 = [pearl("w1", 2), pearl("w2", 2)]
    await made()
    expect(canvas.active.value.key).toBe("pearl:lead:w2")

    ctx.openSide("file", { path: "a.py" })
    listed.c1 = [...listed.c1, pearl("w3", 3)]
    await made()
    expect(canvas.active.value.key).toBe("pearl:lead:w3")
    expect(ctx.side.value.kind).toBe("canvas")

    canvas.pearls.setDraft("pearl:lead:w3", { basedOn: "w3-v3", content: "mine" })
    listed.c1 = [...listed.c1, pearl("w4", 4)]
    await made()
    expect(canvas.active.value.key).toBe("pearl:lead:w3")
    ctx.openSide("question", { id: "q" })
    listed.c1 = [...listed.c1, pearl("w5", 5)]
    await made()
    expect(ctx.side.value.kind).toBe("question")
  })

  it("shows the one made while the lists are read the first time, and none that was there", async () => {
    let answer
    listed.c1 = [pearl("old"), pearl("w1")]
    pearlsAPI.list.mockImplementation(
      () => new Promise((done) => (answer = () => done({ recorded: true, pearls: listed.c1 }))),
    )
    const { ctx, canvas, chat } = await open()
    chat.pearlVersionsHeard["w1-v1"] = true
    answer()
    await flushPromises()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:lead:w1")
  })

  it("shows what any member makes while a channel is open, else only what the creature on view makes", async () => {
    const creatures = [
      { name: "lead", creature_id: "c1" },
      { name: "aide", creature_id: "c2" },
    ]
    const { ctx, canvas, chat, made } = await open({ creatures })
    listed.c1 = [pearl("w1")]
    await made()
    expect(canvas.active.value.key).toBe("pearl:lead:w1")
    listed.c2 = [pearl("w2", 2)]
    await made("aide")
    expect(canvas.active.value.key).toBe("pearl:lead:w1")

    chat.activeTab = "ch:tasks"
    listed.c2 = [...listed.c2, pearl("w3", 3)]
    await made("aide")
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:aide:w3")
  })

  describe("while the first pearl is written", () => {
    const draft = (more) => ({
      index: 0,
      pearl: "",
      kind: "page",
      title: "New",
      text: "<p>",
      chars: 9,
      ...more,
    })

    it("shows it, then the pearl it became, once the list has that version", async () => {
      const { ctx, canvas, chat, made, host } = await open()
      expect(host.draftKey("lead")).toBe("")
      chat.toolDraftByTab.root = draft()
      await flushPromises()
      expect(ctx.side.value.kind).toBe("canvas")
      expect(canvas.active.value).toMatchObject({ key: "draft:lead", name: "New" })
      expect(wrapper.find('[data-test="canvas-mini-entry"]').text()).toBe("New")
      expect(host.isShown(host.draftKey("lead"))).toBe(true)
      canvas.select("draft:lead")

      chat.toolDraftByTab.root = draft({ finished: true, pearlId: "w1", versionId: "w1-v2" })
      listed.c1 = [pearl("w1")]
      await made()
      expect(canvas.active.value.key).toBe("draft:lead")
      listed.c1 = [pearl("w1", 2)]
      await made()
      expect(canvas.active.value.key).toBe("pearl:lead:w1")
      expect(canvas.entries.value).toHaveLength(1)
      expect(chat.toolDraftByTab).toEqual({})
    })

    it("closes again when the call was stopped, and opens for the next one", async () => {
      const { ctx, chat } = await open()
      chat.toolDraftByTab.root = draft()
      await flushPromises()
      delete chat.toolDraftByTab.root
      await flushPromises()
      expect(ctx.side.value).toBe(null)
      chat.toolDraftByTab.root = draft()
      await flushPromises()
      expect(ctx.side.value.kind).toBe("canvas")
    })

    it("closes when nothing came of it, however it was opened, but keeps the other pearls", async () => {
      const { ctx, canvas, chat, made } = await open({ phone: true })
      chat.toolDraftByTab.root = draft()
      await flushPromises()
      expect(ctx.side.value).toBe(null)
      canvas.show("draft:lead")
      delete chat.toolDraftByTab.root
      await flushPromises()
      expect(ctx.side.value).toBe(null)

      chat.toolDraftByTab.root = draft()
      listed.c1 = [pearl("w1")]
      await made()
      canvas.show("draft:lead")
      delete chat.toolDraftByTab.root
      await flushPromises()
      expect(ctx.side.value.kind).toBe("canvas")
      expect(canvas.active.value.key).toBe("pearl:lead:w1")
    })

    it("takes no place from what the user looks at before it is a pearl", async () => {
      listed.c1 = [pearl("w1")]
      const { ctx, canvas, chat, made } = await open()
      canvas.show("pearl:lead:w1")
      chat.toolDraftByTab.root = draft()
      await flushPromises()
      expect(canvas.entries.value.map((entry) => entry.key)).toEqual([
        "draft:lead",
        "pearl:lead:w1",
      ])
      expect(canvas.active.value.key).toBe("pearl:lead:w1")
      chat.toolDraftByTab.root = draft({ finished: true, pearlId: "w2", versionId: "w2-v1" })
      listed.c1 = [pearl("w1"), pearl("w2")]
      await made()
      expect(canvas.active.value.key).toBe("pearl:lead:w2")
      expect(ctx.side.value.kind).toBe("canvas")
      expect(chat.toolDraftByTab).toEqual({})
    })
  })

  it("stays closed on a phone, over a question, and for pearls made earlier", async () => {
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
    busy.ctx.openSide("question", { id: "q" })
    listed.c1 = [pearl("w1")]
    await busy.made()
    expect(busy.ctx.side.value.kind).toBe("question")
  })

  it.each([
    [false, "canvas"],
    [true, undefined],
  ])(
    "comes back after a reload at the pearl and version that were open, on a phone behind the chat (phone: %s)",
    async (phone, side) => {
      listed.c1 = [pearl("w1", 3), pearl("w2", 9)]
      const before = await open({ phone })
      before.canvas.show("pearl:lead:w1", "w1-v2")
      await flushPromises()
      wrapper.unmount()

      setActivePinia(createPinia())
      const after = await open({ phone })
      expect(after.ctx.side.value?.kind).toBe(side)
      expect(after.canvas.active.value.key).toBe("pearl:lead:w1")
      expect(after.canvas.version.value.number).toBe(2)
    },
  )

  it("goes on showing the pearl of a creature that another window gave another name", async () => {
    listed = { c1: [pearl("w1")] }
    const { canvas, instance, ctx } = await open()
    canvas.show("pearl:lead:w1")
    expect(canvas.active.value.key).toBe("pearl:lead:w1")
    ctx.chat._rootSourceName = "chief"
    instance.value = { ...instance.value, creatures: [{ name: "chief", creature_id: "c1" }] }
    await flushPromises()
    expect(canvas.active.value.key).toBe("pearl:chief:w1")
    expect(ctx.side.value.kind).toBe("canvas")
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

  it("reads a session's lists with one request, a browsed branch alone, and offers no restore while browsing", async () => {
    listed.c1 = [pearl("w1", 2)]
    const { canvas, chat, instance, made } = await open({
      creatures: [
        { name: "lead", creature_id: "c1" },
        { name: "worker", creature_id: "c2" },
      ],
    })
    expect(pearlsAPI.session.mock.calls).toEqual([["g1"]])
    expect(pearlsAPI.list).not.toHaveBeenCalled()
    const [{ pearl: shown }] = canvas.entries.value
    expect(canvas.canRestore(shown)).toBe(true)

    chat._browsedBranchByTab.root = true
    chat.branchViewByTab.root = { 1: 1 }
    await made()
    expect(pearlsAPI.list).toHaveBeenCalledTimes(1)
    expect(pearlsAPI.list).toHaveBeenLastCalledWith({ session: "g1", creature: "c1" }, { 1: 1 })
    expect(canvas.canRestore(shown)).toBe(false)

    chat._browsedBranchByTab.root = false
    instance.value = { ...instance.value, state: "paused" }
    expect(canvas.canRestore(shown)).toBe(false)
  })

  it("reads changes that come together with one request, a single one alone", async () => {
    const creatures = [
      { name: "lead", creature_id: "c1" },
      { name: "worker", creature_id: "c2" },
    ]
    const { canvas, chat, instance, made } = await open({ creatures })
    listed.c2 = [pearl("w2")]
    chat.pearlRevisionByTab.worker = 1
    await made()
    expect(pearlsAPI.session).toHaveBeenCalledTimes(2)
    expect(canvas.entries.value.map((entry) => entry.pearl.creature)).toEqual(["worker"])
    await made("worker")
    expect(pearlsAPI.session).toHaveBeenCalledTimes(2)
    expect(pearlsAPI.list.mock.calls).toEqual([[{ session: "g1", creature: "c2" }, null]])

    instance.value = { ...instance.value, creatures: [creatures[0]] }
    await flushPromises()
    expect(canvas.entries.value).toEqual([])
  })

  it("keeps a block the user opens as a pearl of the conversation it is in", async () => {
    listed.c1 = [pearl("w1")]
    const creatures = [
      { name: "lead", creature_id: "c1" },
      { name: "worker", creature_id: "c2" },
    ]
    const { ctx, canvas, chat, pin } = await open({ creatures })
    const made = { ...pearl("p1"), kind: "code", title: "code.py" }
    pearlsAPI.make.mockResolvedValue({ recorded: true, pearls: [made], pearl_id: "p1" })
    ctx.secondFocused.value = true
    chat.secondTab = "worker"
    await pin({ content: "print(1)", lang: "py" })
    expect(pearlsAPI.make.mock.calls).toEqual([
      [
        { session: "g1", creature: "c2" },
        { kind: "code", title: "code.py", content: "print(1)" },
      ],
    ])
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.key).toBe("pearl:worker:p1")
    expect(canvas.locals.artifacts).toEqual([])
  })

  it("shows a block only here when no session keeps it, or that fails", async () => {
    const { ctx, canvas, pin } = await open()
    pearlsAPI.make.mockRejectedValue(new Error("read-only"))
    await pin({ content: "print(1)", lang: "py" })
    await flushPromises()
    expect(ctx.side.value.kind).toBe("canvas")
    expect(canvas.active.value.local.content).toBe("print(1)")

    pearlsAPI.make.mockClear()
    canvas.pearls.lists.lead.recorded = false
    await pin({ content: "print(2)", lang: "py" })
    await flushPromises()
    expect(pearlsAPI.make).not.toHaveBeenCalled()
    expect(canvas.active.value.local.content).toBe("print(2)")
  })
})
