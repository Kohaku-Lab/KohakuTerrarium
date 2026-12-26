import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { defineComponent, h, nextTick } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { useChatStore } from "@/features/chat/store/chat"
import {
  chatViewState,
  indexOfSemanticKey,
  semanticKey,
} from "@/features/chat/transcript/chatRenderWindow"
import { helpersOf } from "@/features/looks/helpers/animals"
import { noteView } from "@/features/chat/store/history/held"
import TabItem from "@/features/shell/tabs/strip/TabItem.vue"
import { useAttentionEffects } from "@/features/attention/store/useAttentionEffects"
import {
  clearAttentionRegistry,
  subscribeAttention,
  workForScope,
} from "@/state/attention/attention"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import api, { agentAPI, sessionAPI, terrariumAPI } from "@/platform/api/api"

function event(id, type = "user_message", extra = {}) {
  return {
    type,
    event_id: id,
    turn_index: id,
    branch_id: 0,
    content: String(id),
    _history_key: `e:${id}`,
    ...extra,
  }
}
function page(
  events,
  { before = "b20", after = "a30", older = true, stream = "events", ...extra } = {},
) {
  return {
    events: stream === "events" ? events : [],
    messages: stream === "events" ? [] : events,
    history_page: {
      version: 1,
      stream,
      history_id: "h1",
      before,
      after,
      has_older: older,
      has_newer: false,
      reset_required: false,
    },
    live_job_ids: [],
    is_processing: false,
    ...extra,
  }
}
const content = (chat) =>
  (chat.messagesByTab.root || []).map(
    (m) => m.content || m.parts?.map((p) => p.content || p.result).join(""),
  )
let chat
beforeEach(() => {
  clearAttentionRegistry()
  setActivePinia(createPinia())
  _resetWaitingForTests()
  chat = useChatStore("s1")
  chat._instanceId = "instance"
  chat._instanceGraphId = "graph"
  chat.activeTab = "root"
})
afterEach(() => {
  chat._cleanup()
  _resetWaitingForTests()
  vi.restoreAllMocks()
})

describe("paged history consumers", () => {
  it("drops stale edit targets on a narrower reload and restores them with older history", async () => {
    const edits = [1, 2].map((branch) =>
      event(branch, "user_message", {
        turn_index: 1,
        branch_id: branch,
        content: `edit ${branch}`,
      }),
    )
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page(edits, { older: false }))
      .mockResolvedValueOnce(page([edits[1]]))
      .mockResolvedValueOnce(page([edits[0]], { before: "b1", older: false }))

    await chat.initHistoryPage("root")
    const user = chat.messagesByTab.root[0]
    expect(user.userGroupBranches).toEqual([1, 2])
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root[0]).toBe(user)
    expect(user).toMatchObject({ turnIndex: 1, content: "edit 2" })
    expect(user.branchAnchor).toBeUndefined()
    expect(user.userGroupCount).toBeUndefined()
    expect(user.currentUserGroupIdx).toBeUndefined()
    expect(user.userGroupBranches).toBeUndefined()
    expect(user.branches).toBeUndefined()
    expect(user.currentBranch).toBeUndefined()
    expect(user.latestBranch).toBeUndefined()

    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(chat.messagesByTab.root[0]).toBe(user)
    expect(user).toMatchObject({
      branchAnchor: "user",
      userGroupCount: 2,
      currentUserGroupIdx: 1,
      userGroupBranches: [1, 2],
      currentBranch: 2,
    })
  })

  function holdFollowUp() {
    chat.queuedMessagesByTab.root = [
      { id: "u_a", role: "user", content: "next", eventId: "c_a", backendQueued: true },
    ]
    chat._onMessage({ type: "activity", activity_type: "interrupt", source: "root" })
    chat._onMessage({ type: "processing_end", source: "root", turn_index: 20, branch_id: 0 })
  }

  it("ends a held follow-up at once when its first read resets the page", async () => {
    const reset = page([], { after: null, older: false })
    reset.history_page.reset_required = true
    const read = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)], { is_processing: true }))
    expect(await chat._loadHistory("root")).toBe(true)
    holdFollowUp()

    read.mockResolvedValueOnce(reset).mockResolvedValueOnce(page([event(20), event(21)]))
    expect(await chat._resyncHistory("root")).toBe(true)
    expect(chat.processingByTab.root).toBe(false)
    expect(chat._queuedFollowUpByTab).toEqual({})
    expect(content(chat)).toEqual(["20", "21"])
  })

  it("does not call a creature done by a copy that cannot know it", async () => {
    const read = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)], { is_processing: true }))
      .mockResolvedValueOnce(page([event(20), event(21)], { is_processing: null }))
      .mockResolvedValueOnce(page([event(20), event(21)]))
    for (const works of [true, true, false]) {
      await chat.initHistoryPage("root")
      expect(chat.processingByTab.root).toBe(works)
      expect(chat.attentionByTab.root.processing).toBe(works)
    }
    expect(read).toHaveBeenCalledTimes(3)
  })

  it("keeps a pending edit running when the held follow-up is dropped for it", async () => {
    vi.spyOn(console, "warn").mockImplementation(() => {})
    const read = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)], { is_processing: true }))
    expect(await chat._loadHistory("root")).toBe(true)
    let refuse
    vi.spyOn(agentAPI, "editMessage").mockImplementation(
      () => new Promise((_, reject) => (refuse = reject)),
    )
    vi.useFakeTimers()
    try {
      holdFollowUp()
      const edit = chat.editMessage(0, "edited", {})
      await vi.waitFor(() => expect(refuse).toBeTypeOf("function"))

      read.mockResolvedValue(page([event(21)]))
      await chat._resyncHistory("root")
      expect(chat.processingByTab.root).toBe(true)
      expect(content(chat)[0]).toBe("edited")

      refuse(Object.assign(new Error("refused"), { response: { status: 409, data: {} } }))
      expect((await edit).ok).toBe(false)
      await vi.advanceTimersByTimeAsync(400)
      expect(chat.processingByTab.root).toBe(false)
      expect(chat._queuedFollowUpByTab).toEqual({})
      expect(content(chat)).toEqual(["20", "21"])
    } finally {
      vi.useRealTimers()
    }
  })

  it("holds a queued follow-up until a paged read made during the hold reports idle", async () => {
    const read = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)], { is_processing: true }))
    expect(await chat._loadHistory("root")).toBe(true)
    let finishEarly
    read.mockImplementationOnce(() => new Promise((resolve) => (finishEarly = resolve)))
    vi.useFakeTimers()
    try {
      const early = chat._resyncHistory("root")
      await vi.waitFor(() => expect(finishEarly).toBeTypeOf("function"))
      vi.advanceTimersByTime(50)
      holdFollowUp()

      const joined = chat._resyncHistory("root")
      await vi.advanceTimersByTimeAsync(0)
      finishEarly(page([event(21)], { after: "a31" }))
      expect(await early).toBe(false)
      expect(await joined).toBe(false)
      expect(chat.processingByTab.root).toBe(true)

      read.mockResolvedValueOnce(page([event(22)], { after: "a32", is_processing: true }))
      await vi.advanceTimersByTimeAsync(400)
      expect(chat.processingByTab.root).toBe(true)
      expect(content(chat)).not.toContain("22")

      read.mockResolvedValueOnce(page([event(23)], { after: "a33" }))
      await vi.advanceTimersByTimeAsync(2000)
      expect(chat.processingByTab.root).toBe(false)
      expect(chat._queuedFollowUpByTab).toEqual({})
      expect(content(chat)).toEqual(["20", "22", "23"])
    } finally {
      vi.useRealTimers()
    }
  })

  it("loads the real live entry point with a bounded request and refreshes after the loaded head", async () => {
    const full = vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue({ events: [] })
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20), event(21)]))
      .mockResolvedValueOnce(page([event(10)], { before: "b10", after: "a10", older: false }))
      .mockResolvedValueOnce(page([event(22)], { before: "b22", after: "a22", older: true }))
    expect(await chat._loadHistory("root")).toBe(true)
    expect(full).not.toHaveBeenCalled()
    expect(api).toHaveBeenCalledWith("graph", "root", expect.objectContaining({ limit: 400 }))
    expect(content(chat)).toEqual(["20", "21"])
    expect(chat.tokenUsage.root.partial).toBe(true)
    chat._restoreTokenUsage("root", [
      event(1, "token_usage", { total_tokens: 900 }),
      event(2, "subagent_result", { job_id: "old-agent", total_tokens: 300 }),
    ])
    expect(chat.historyPageByTab.root.hasOlder).toBe(true)
    chat.processingByTab.root = true
    await chat.prefetchOlderHistory("root")
    expect(content(chat)).toEqual(["20", "21"])
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(content(chat)).toEqual(["10", "20", "21"])
    expect(chat.processingByTab.root).toBe(true)
    expect(chat.tokenUsage.root.total).toBe(900)
    // The oldest page is loaded, so the totals are no longer partial.
    expect(chat.tokenUsage.root.partial).toBe(false)
    chat._appendStreamChunk("root", "live")
    await chat._resyncHistory("root")
    expect(full).not.toHaveBeenCalled()
    expect(api.mock.calls[2][2]).toMatchObject({ after: "a30", history_id: "h1" })
    expect(content(chat)).toEqual(["10", "20", "21", "22"])
    expect(chat.historyPageByTab.root.hasOlder).toBe(false)
    full.mockResolvedValueOnce({ events: [event(40)] })
    chat.tokenUsage.root.partial = true
    await chat._resyncHistory("root", { full: true })
    expect(chat.tokenUsage.root.partial).toBe(false)
    expect(full).toHaveBeenCalledTimes(1)
    full.mockResolvedValueOnce({ messages: [{ role: "user", content: "snapshot only" }] })
    chat.tokenUsage.root.partial = true
    await chat._resyncHistory("root", { full: true })
    expect(chat.tokenUsage.root.partial).toBe(false)
    full.mockResolvedValueOnce({ events: [] })
    chat.tokenUsage.root.partial = true
    await chat._resyncHistory("root", { full: true, initialLoad: true })
    expect(chat.tokenUsage.root.partial).toBe(false)
    api.mockResolvedValueOnce(page([event(50)]))
    await chat._resyncHistory("root")
    expect(full).toHaveBeenCalledTimes(3)
    expect(content(chat)).toEqual(["50"])
    expect(chat.historyPageByTab.root.hasOlder).toBe(true)
    // A reconnect resync keeps the materialized older range instead of
    // resetting to the newest page.
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(page([event(60)]))
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    const merged = chat.messagesByTab.root.length
    expect(merged).toBeGreaterThan(1)
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(page([], { after: "a60" }))
    await chat._resyncHistory("root", { initialLoad: true })
    expect(chat.messagesByTab.root.length).toBe(merged)

    const inline = [
      { type: "text", text: "caption" },
      {
        type: "file",
        file: { name: "a.bin", data_base64: "A".repeat(1024 * 1024) },
        extension: { nested: [{ value: "original" }] },
      },
      { type: "vendor", extension: { value: [null, { keep: true }] } },
    ]
    const source = event(70, "user_message", { content: inline, pending_id: "inline-id" })
    api.mockResolvedValueOnce(page([source], { older: false }))
    await chat.initHistoryPage("root")
    const row = chat.messagesByTab.root[0]
    const echo = structuredClone(inline)
    chat._onMessage({ type: "user_input", source: "root", pending_id: "inline-id", content: echo })
    expect(chat.messagesByTab.root[0]).toBe(row)
    expect(chat.messagesByTab.root).toHaveLength(1)
    row.rawContent[2].extension.value[1].keep = false
    echo[1].extension.nested[0].value = "echo changed"
    expect(source.content[2].extension.value[1].keep).toBe(true)
    expect(row.rawContent[1].extension.nested[0].value).toBe("original")
    api.mockResolvedValueOnce(page([source], { older: false }))
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root[0].rawContent[2].extension.value[1].keep).toBe(true)
    expect(source.content[1].file.data_base64).toHaveLength(1024 * 1024)

    chat.tabs = ["root", "bob"]
    chat.messagesByTab.bob = []
    chat.runningJobs = {}
    api.mockImplementation(async (_session, target) => ({
      ...page([event(80, "text", { content: target })], { older: false }),
      live_job_ids: [`${target}-job`],
    }))
    for (const order of [
      ["root", "bob"],
      ["bob", "root"],
    ]) {
      for (const target of order) await chat.initHistoryPage(target)
      expect(chat.runningJobs).toMatchObject({
        "root-job": { tab: "root" },
        "bob-job": { tab: "bob" },
      })
    }
    chat._onMessage({
      type: "activity",
      activity_type: "tool_done",
      source: "root",
      job_id: "bob-job",
    })
    expect(chat.runningJobs["bob-job"].tab).toBe("bob")
    for (const target of ["bob", "root"]) {
      chat._onMessage({
        type: "activity",
        activity_type: "tool_done",
        source: target,
        job_id: `${target}-job`,
      })
      expect(chat.runningJobs[`${target}-job`]).toBeUndefined()
      if (target === "bob") expect(chat.runningJobs["root-job"].tab).toBe("root")
    }
    expect(chat.runningJobs).toEqual({})
  })

  it.each([true, false])(
    "leaves no gap when the first row is a line about earlier turns, working: %s",
    async (working) => {
      const away = { kind: "away", turn: 5, turn_index: null, branch_id: null, content: "" }
      const newest = [event(21), event(22), event(23, "file_note", away)]
      vi.spyOn(terrariumAPI, "getHistoryPage")
        .mockResolvedValueOnce(page(newest, { is_processing: working }))
        .mockResolvedValueOnce(page([event(4), event(5), event(20)], { older: false }))
      const rows = () => chat.messagesByTab.root.map((m) => m.content || m.role)
      await chat.initHistoryPage("root")
      expect(rows()).toEqual(["file_note", "21", "22"])
      await chat.prefetchOlderHistory("root")
      expect(chat.materializeOlderHistory("root").applied).toBe(true)
      expect(rows()).toEqual(["4", "file_note", "5", "20", "21", "22"])
    },
  )

  it("keeps a delayed older response cache-only and rejects materialization after history mutation", async () => {
    let release
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)]))
      .mockImplementationOnce(
        () =>
          new Promise((r) => {
            release = r
          }),
      )
    await chat.initHistoryPage("root")
    const pending = chat.prefetchOlderHistory("root")
    release(page([event(10)], { before: "b10", older: false }))
    await pending
    expect(content(chat)).toEqual(["20"])
    chat._appendStreamChunk("root", "live")
    expect(chat.materializeOlderHistory("root").applied).toBe(false)
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(page([event(30)]))
    const before = content(chat)
    await chat.prefetchOlderHistory("root")
    expect(content(chat)).toEqual(before)
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(content(chat)).toEqual(["10", "20", "30"])
    const pin = vi.fn()
    chat.materializeOlderHistory("root", pin)
    expect(pin).not.toHaveBeenCalled()
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce({
      ...page([]),
      history_page: { ...page([]).history_page, reset_required: true },
    })
    await chat.initHistoryPage("root")
    expect(chat.historyPageByTab.root.resetRequired).toBe(true)
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(page([event(60)]))
    await chat.initHistoryPage("root")
    expect(chat.historyPageByTab.root.resetRequired).toBe(false)
    expect(content(chat)).toEqual(["60"])
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(
      page([
        event(70, "ask_text", {
          ui_event_id: "prompt",
          interactive: true,
          surface: "chat",
          payload: { prompt: "Reply" },
        }),
      ]),
    )
    await chat.initHistoryPage("root")
    expect(chat.attentionByTab.root.pending).toEqual(new Set(["prompt"]))
    expect(chat._appliedMaxEventIdByTab.root).toBe(70)

    chat._onMessage({ type: "ui_supersede", source: "root", event_id: "prompt" })
    const favicon = document.createElement("link")
    favicon.rel = "icon"
    favicon.href = "/favicon.ico"
    document.head.append(favicon)
    const wrapper = mount(
      defineComponent({
        setup() {
          useAttentionEffects()
          return () => h(TabItem, { tab: { id: "attach:s1", kind: "attach", target: "s1" } })
        },
      }),
    )
    try {
      const prompts = ["ask-replied", "ask-expired"].map((widgetId, index) =>
        event(71 + index, "widget", {
          widget_id: widgetId,
          renderer: "kt.ask_text",
          interactive: true,
          spec: { prompt: widgetId },
        }),
      )
      vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(page(prompts, { older: false }))
      await chat.initHistoryPage("root")
      await nextTick()
      expect(wrapper.find('[title="Waiting for you"]').classes()).toContain("i-carbon-help")
      expect(decodeURIComponent(favicon.href)).toContain("#d4920a")

      // It can be answered while the machine of the creature is away.
      chat.awayByTab = { root: "desk" }
      await nextTick()
      expect(wrapper.find('[title="Waiting for you"]').exists()).toBe(true)
      chat.awayByTab = {}
      await nextTick()
      expect(wrapper.find('[title="Waiting for you"]').exists()).toBe(true)

      chat._ws = { readyState: WebSocket.OPEN, send: vi.fn() }
      expect(chat.submitUIReply("root", "ask-replied", "submit", { text: "answer" })).toBe(true)
      const closes = []
      for (const [index, reason] of ["replied", "timeout"].entries()) {
        const widgetId = prompts[index].widget_id
        chat._onMessage({
          type: "widget_close",
          source: "root",
          event_id: widgetId,
          payload: { reason },
        })
        closes.push(event(73 + index, "widget_close", { widget_id: widgetId, reason }))
        expect(chat.attentionSummary("root").pending).toBe(1 - index)
        await nextTick()
        expect(wrapper.find('[title="Waiting for you"]').exists()).toBe(index === 0)
        if (index === 0) expect(decodeURIComponent(favicon.href)).toContain("#d4920a")
      }
      expect(chat.messagesByTab.root[0].replied).toBe(true)
      expect(chat.messagesByTab.root[1].timedOut).toBe(true)
      expect(favicon.getAttribute("href")).toBe("/favicon.ico")

      vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(
        page([...prompts, ...closes], { older: false }),
      )
      await chat.initHistoryPage("root")
      await nextTick()
      expect(chat.attentionSummary("root").pending).toBe(0)
      expect(wrapper.find('[title="Waiting for you"]').exists()).toBe(false)
      expect(favicon.getAttribute("href")).toBe("/favicon.ico")
    } finally {
      wrapper.unmount()
      favicon.remove()
    }
  })

  it("reuses the saved source for older reads, maps channel messages, and never starts saved jobs", async () => {
    const api = vi
      .spyOn(sessionAPI, "getHistoryPage")
      .mockResolvedValueOnce({
        ...page([{ _history_key: "c20", sender: "a", content: "new" }], { stream: "channel" }),
        live_job_ids: ["alice-job", "bob-job"],
        is_processing: true,
      })
      .mockResolvedValueOnce(
        page([{ _history_key: "c10", sender: "b", content: "old" }], {
          stream: "channel",
          older: false,
        }),
      )
    const live = vi.spyOn(terrariumAPI, "getHistoryPage")
    await chat.initHistoryPage("root", { kind: "saved", sessionName: "saved-one" })
    expect(chat.runningJobs).toEqual({})
    expect(chat.processingByTab.root).toBe(false)
    await chat.prefetchOlderHistory("root")
    chat.materializeOlderHistory("root")
    expect(content(chat)).toEqual(["old", "new"])
    expect(chat.messagesByTab.root.map((m) => m.id)).toEqual(["ch_c10", "ch_c20"])
    expect(api.mock.calls[1].slice(0, 2)).toEqual(["saved-one", "root"])
    expect(live).not.toHaveBeenCalled()
    expect(chat.runningJobs).toEqual({})
    api.mockResolvedValueOnce({
      ...page([event(40, "text", { content: "saved reply" })], { older: false }),
      live_job_ids: ["alice-job", "bob-job"],
      is_processing: true,
    })
    await chat.initHistoryPage("root", { kind: "saved", sessionName: "saved-one" })
    expect(content(chat)).toEqual(["saved reply"])
    expect(chat.runningJobs).toEqual({})
    expect(chat.processingByTab.root).toBe(false)
    expect(live).not.toHaveBeenCalled()
  })

  it("uses explicit snapshot fallback only for an empty event source", async () => {
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([], { before: null, after: null, older: false }))
      .mockResolvedValueOnce(
        page([{ role: "user", content: "snapshot", _history_key: "s1" }], {
          stream: "snapshot",
          older: false,
        }),
      )
    await chat.initHistoryPage("root")
    expect(api.mock.calls[1][2]).toMatchObject({ stream: "snapshot", limit: 400 })
    expect(content(chat)).toEqual(["snapshot"])
  })

  it("a session that started empty reads events on refresh, so replies get their turn ids", async () => {
    const turn = { turn_index: 1, branch_id: 1 }
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([], { before: null, after: null, older: false }))
      .mockResolvedValueOnce(
        page([], { stream: "snapshot", before: null, after: null, older: false }),
      )
      .mockResolvedValueOnce(
        page(
          [
            event(1, "user_input", { ...turn, content: "hi" }),
            event(2, "processing_start", turn),
            event(3, "text", { ...turn, content: "hello" }),
            event(4, "processing_end", turn),
          ],
          { before: null, older: false },
        ),
      )
    await chat.initHistoryPage("root")
    expect(api.mock.calls[1][2]).toMatchObject({ stream: "snapshot" })
    await chat.refreshHistoryHead("root")
    expect(api.mock.calls[2][2].stream).toBeUndefined()
    const reply = chat.messagesByTab.root.find((m) => m.role === "assistant")
    expect(reply).toMatchObject({ turnIndex: 1, branchId: 1 })
  })

  it.each([false, true])(
    "reconciles response controls across a split error (partial: %s)",
    async (partial) => {
      const turn = (id, type, branch, extra = {}) =>
        event(id, type, { turn_index: 1, branch_id: branch, content: "hi", ...extra })
      const older = [
        turn(1, "user_message", 1),
        turn(2, "processing_start", 1),
        turn(3, "text_chunk", 1),
        turn(4, "processing_end", 1),
        turn(5, "user_message", 2),
        turn(6, "processing_start", 2),
        ...(partial ? [turn(7, "text_chunk", 2, { content: "partial" })] : []),
      ]
      const newer = [
        turn(8, "processing_error", 2, { error: "boom" }),
        turn(9, "processing_end", 2),
      ]
      vi.spyOn(terrariumAPI, "getHistoryPage")
        .mockResolvedValueOnce(page(newer))
        .mockResolvedValueOnce(page(older, { older: false }))
        .mockResolvedValueOnce(page([...older, ...newer], { older: false }))
        .mockResolvedValueOnce(page([...older.slice(4), ...newer]))
        .mockResolvedValueOnce(page([...older.filter((e) => e.event_id !== 7), ...newer]))
        .mockResolvedValueOnce(page([...older, ...newer], { older: false }))
      await chat.initHistoryPage("root")
      const error = chat.messagesByTab.root.find((row) => row.role === "error")
      expect(error.isResponse).toBe(true)
      await chat.prefetchOlderHistory("root")
      expect(chat.materializeOlderHistory("root").applied).toBe(true)
      expect(chat.messagesByTab.root.find((row) => row.role === "error")).toBe(error)
      const owners = () =>
        chat.messagesByTab.root.filter((row) => row.parts?.length || row.isResponse)
      expect(owners().map((row) => row.role)).toEqual([partial ? "assistant" : "error"])
      expect(owners()[0].assistantBranches).toEqual([1, 2])
      const owner = owners()[0]
      await chat.initHistoryPage("root")
      expect(owners().map((row) => row.role)).toEqual([partial ? "assistant" : "error"])
      await chat.initHistoryPage("root")
      expect(owners()[0]).toBe(owner)
      function expectNoNavigator(row) {
        expect(row.branchAnchor).toBeUndefined()
        expect(row.assistantBranchCount).toBeUndefined()
        expect(row.currentAssistantIdx).toBeUndefined()
        expect(row.assistantBranches).toBeUndefined()
        expect(row.branches).toBeUndefined()
        expect(row.currentBranch).toBeUndefined()
        expect(row.latestBranch).toBeUndefined()
        expect(row.branchId).toBe(2)
      }
      expectNoNavigator(owner)

      // A resync can restore partial output after an error already had a navigator.
      await chat.initHistoryPage("root")
      expect(error.isResponse).toBe(true)
      expect(error.assistantBranches).toEqual([1, 2])
      await chat.initHistoryPage("root")
      expect(error.isResponse).toBe(!partial)
      if (partial) expectNoNavigator(error)
      expect(owners()).toHaveLength(1)
      expect(owners()[0].assistantBranches).toEqual([1, 2])
    },
  )

  it("preserves duplicate provenance and remaps an assistant boundary after older text merges", async () => {
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20, "text", { content: "later" })]))
      .mockResolvedValueOnce(page([event(10, "text", { content: "earlier " })], { older: false }))
    await chat.initHistoryPage("root")
    await chat.prefetchOlderHistory("root")
    chat.materializeOlderHistory("root")
    expect(content(chat)).toEqual(["earlier later"])
    expect(chat.messagesByTab.root[0]._historyKeys).toEqual(["e:10", "e:20"])
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(
      page([event(30, "user_input"), event(31, "user_message", { turn_index: 30 })]),
    )
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root[0]._historyKeys).toEqual(["e:30", "e:31"])
    vi.mocked(terrariumAPI.getHistoryPage)
      .mockResolvedValueOnce(
        page([
          event(40, "processing_start"),
          event(41, "subagent_tool", {
            activity: "tool_start",
            tool_name: "bash",
            subagent: "worker",
            job_id: "sa",
            detail: "cmd",
          }),
          event(42, "background_result", { job_id: "sa", label: "worker" }),
          event(43, "processing_error", { error: "boom" }),
        ]),
      )
      .mockResolvedValueOnce(
        page([event(39, "user_input", { content: "older" })], { older: false }),
      )
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root.map((m) => m.role)).toEqual(["assistant", "bg_result", "error"])
    expect(chat.messagesByTab.root.every((m) => m._historyKeys?.length)).toBe(true)
    const anchors = chat.messagesByTab.root.map((m) => semanticKey(m))
    expect(anchors).toEqual(["e:40", "e:42", "e:43"])
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(content(chat)[0]).toBe("older")
    expect(anchors.map((key) => indexOfSemanticKey(chat.messagesByTab.root, key))).not.toContain(-1)
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce(
      page([
        event(80, "user_message"),
        event(81, "text", {
          content: "preview",
          _history_truncated: true,
          _history_detail: "opaque",
        }),
      ]),
    )
    vi.spyOn(terrariumAPI, "getHistoryDetail").mockResolvedValueOnce({
      record: { _history_key: "e:81", _history_truncated: false, content: "full" },
      history_page: { version: 1, stream: "events", history_id: "h1" },
    })
    await chat.initHistoryPage("root")
    chat.processingByTab.root = true
    expect((await chat.loadHistoryRecord("root", "e:81")).applied).toBe(true)
    expect(chat.processingByTab.root).toBe(true)
    vi.mocked(terrariumAPI.getHistoryPage).mockResolvedValueOnce({
      events: [event(90, "user_message")],
      is_processing: true,
    })
    chat.processingByTab.root = false
    await chat.initHistoryPage("root")
    expect(chat.processingByTab.root).toBe(true)
  })

  it("reads the history again when the server followed the creature only later", async () => {
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)]))
      .mockResolvedValue(page([event(20), event(21)]))
    await chat._loadHistory("root")
    expect(content(chat)).toEqual(["20"])
    chat.tabs = ["root"]
    chat.wsStatus = "open"
    chat._historyLoaded = true
    // Turn 21 came between the first read and this frame.
    chat._onMessage({ type: "attached" })
    await vi.waitFor(() => expect(content(chat)).toEqual(["20", "21"]))
    expect(api).toHaveBeenCalledTimes(2)
  })

  it("adds an older page above a reply that keeps streaming", async () => {
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20), event(21)], { is_processing: true }))
      .mockResolvedValueOnce(page([event(10), event(11)], { before: "b10" }))
      .mockResolvedValueOnce(page([event(5)], { before: "b5", older: false }))
    await chat._loadHistory("root")
    expect(chat.processingByTab.root).toBe(true)
    chat._onMessage({ type: "text", source: "root", content: "streamed " })
    const live = chat.messagesByTab.root.at(-1)

    const fetching = chat.prefetchOlderHistory("root")
    // Chunks land while the page is in flight and again before it is applied.
    chat._onMessage({ type: "text", source: "root", content: "while " })
    expect((await fetching).cached).toBe(true)
    chat._onMessage({ type: "text", source: "root", content: "reading" })
    expect(chat.materializeOlderHistory("root").applied).toBe(true)

    // One request for the older page; the head is not read again.
    expect(api).toHaveBeenCalledTimes(2)
    expect(api.mock.calls[1][2]).toMatchObject({ before: "b20", history_id: "h1" })
    expect(content(chat)).toEqual(["10", "11", "20", "21", "streamed while reading"])
    expect(chat.messagesByTab.root.at(-1)).toBe(live)
    expect(chat.eventsByTab.root.map((row) => row.event_id)).toEqual([10, 11, 20, 21])
    expect(chat.processingByTab.root).toBe(true)
    expect(chat.historyPageByTab.root.hasOlder).toBe(true)

    // The reply goes on in the same row, and the next page goes above the last.
    chat._onMessage({ type: "text", source: "root", content: "!" })
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(content(chat)).toEqual(["5", "10", "11", "20", "21", "streamed while reading!"])
    expect(chat.messagesByTab.root.at(-1)).toBe(live)
    expect(chat.historyPageByTab.root.hasOlder).toBe(false)
  })

  it("calls work without an end interrupted only where that is known", async () => {
    const call = event(20, "tool_call", { name: "read", call_id: "job", args: {}, ts: 1 })
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(page([call], { older: false }))
    const status = () => chat.messagesByTab.root[0].parts[0].status
    chat.awayByTab = { root: "desk" }
    await chat._loadHistory("root")
    expect([status(), chat.runningJobs]).toEqual(["running", {}])
    chat.awayByTab = {}
    await chat._loadHistory("root")
    expect(status()).toBe("interrupted")
  })

  it("continues a turn cut by the page boundary without undoing live tool results", async () => {
    const turn = { turn_index: 5, branch_id: 1 }
    const call = event(20, "tool_call", { name: "read", call_id: "job", args: {}, ts: 1, ...turn })
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(
        page([call, event(21, "text", turn)], { live_job_ids: ["job"], is_processing: true }),
      )
      .mockResolvedValueOnce(
        page([event(18, "user_message", turn), event(19, "text", turn)], {
          before: "b18",
          older: false,
        }),
      )
    await chat._loadHistory("root")
    expect(chat.messagesByTab.root).toHaveLength(1)
    const row = chat.messagesByTab.root[0]
    const tool = row.parts.find((part) => part.type === "tool")
    expect(tool.status).toBe("running")
    chat._onMessage({
      type: "activity",
      activity_type: "tool_done",
      source: "root",
      job_id: "job",
      name: "read",
      result: "file body",
    })
    expect(tool.status).toBe("done")
    // The reply goes on live in this same row, part way through a block.
    row._streaming = true
    chat._onMessage({ type: "text", source: "root", content: "<ui><card>" })
    const live = row.parts.at(-1)
    expect(live).toMatchObject({ type: "text", content: "<ui><card>", _streaming: true })
    const shown = [...row.parts]

    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    const rows = chat.messagesByTab.root
    expect(rows.map((message) => message.role)).toEqual(["user", "assistant"])
    expect(rows[1]).toBe(row)
    // The earlier text of the turn now leads the row; what it showed is untouched.
    expect(row.parts[0]).toMatchObject({ type: "text", content: "19" })
    expect(row.parts.slice(1)).toEqual(shown)
    expect(row.parts.slice(1).every((part, index) => part === shown[index])).toBe(true)
    expect(row.parts.filter((part) => part.type === "tool")).toEqual([tool])
    expect(tool.status).toBe("done")
    expect(chat.runningJobs.job).toBeUndefined()
    // The block finishes in the part it began in.
    chat._onMessage({ type: "text", source: "root", content: "</card></ui>" })
    expect(row.parts.at(-1)).toBe(live)
    expect(live.content).toBe("<ui><card></card></ui>")
    expect(live._streaming).toBe(true)
  })

  it("tells after opening which jobs run in the background", async () => {
    const call = (id, name, extra) => event(id, "tool_call", { name, call_id: name, ...extra })
    vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValue(
      page(
        [
          call(20, "server", { background: true }),
          call(21, "build"),
          event(22, "activity:task_promoted", { job_id: "build" }),
          call(23, "read"),
          event(24, "subagent_call", { name: "explore", job_id: "explore", background: false }),
        ],
        { live_job_ids: ["server", "build", "read", "explore"], is_processing: true },
      ),
    )
    await chat._loadHistory("root")
    const names = (jobs) => jobs.map(({ name }) => name).sort()
    const { commands, subagents } = helpersOf(chat.runningJobs, "root")
    expect([names(commands), names(subagents)]).toEqual([["build", "server"], ["explore"]])
    expect(chat.runningJobs.read.promotable).toBe(true)
    // Moved there on this page; the log that is read again does not know it yet.
    chat._onMessage({
      type: "activity",
      activity_type: "task_promoted",
      source: "root",
      job_id: "read",
    })
    await chat._loadHistory("root")
    expect(names(helpersOf(chat.runningJobs, "root").commands)).toEqual(["build", "read", "server"])
  })

  it("leaves the screen alone when its rows are not in the longer history", async () => {
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20)], { is_processing: true }))
      .mockResolvedValueOnce(page([event(10)], { before: "b10", older: false }))
    await chat._loadHistory("root")
    chat._onMessage({ type: "text", source: "root", content: "live" })
    // The history row on screen is not among the rows the longer history gives.
    chat.messagesByTab.root[0]._historyKeys = ["e:other"]
    chat.messagesByTab.root[0].id = "other"
    const before = [...chat.messagesByTab.root]
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(false)
    expect(chat.messagesByTab.root).toEqual(before)
  })

  it("puts older rows above live output when no row on screen came from history", async () => {
    const turn = { turn_index: 9, branch_id: 0 }
    vi.spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([event(20, "plugin_hook_timing", turn)], { is_processing: true }))
      .mockResolvedValueOnce(
        page([event(10), event(18, "user_message", turn), event(19, "text", turn)], {
          before: "b10",
          older: false,
        }),
      )
    await chat._loadHistory("root")
    expect(chat.messagesByTab.root).toEqual([])
    chat._onMessage({ type: "text", source: "root", content: " live", ...turn })
    const live = chat.messagesByTab.root[0]
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(chat.messagesByTab.root.map((row) => row.role)).toEqual(["user", "user", "assistant"])
    expect(content(chat)).toEqual(["10", "18", "19 live"])
    expect(chat.messagesByTab.root[2]).toBe(live)
  })

  it("shows a running turn the same whole or cut into pages at any record", async () => {
    const turn = { turn_index: 5, branch_id: 1 }
    let id = 10
    const add = (type, extra) => event(id++, type, { ...turn, content: undefined, ...extra })
    const say = (content) => add("text_chunk", { content, chunk_seq: 0 })
    const call = (job) => add("tool_call", { name: "read", call_id: job, args: { path: job } })
    const done = (job) => add("tool_result", { name: "read", call_id: job, output: `out ${job}` })
    const child = (activity, detail) =>
      add("subagent_tool", {
        subagent: "explore",
        job_id: "s",
        tool_name: "grep",
        activity,
        detail,
      })
    const records = [
      event(5, "user_message", { turn_index: 4, branch_id: 1, content: "before" }),
      add("user_message", { content: "go" }),
      add("processing_start"),
      say("one "),
      say("two "),
      call("a"),
      call("b"),
      done("b"),
      done("a"),
      say("three "),
      add("subagent_call", { name: "explore", job_id: "s", task: "look" }),
      child("tool_start", "first"),
      child("tool_done", "found"),
      child("tool_start", "second"),
      add("subagent_result", { name: "explore", job_id: "s", output: "done" }),
      call("c"),
      say("four "),
      done("c"),
    ]
    const parts = (list) =>
      list.map((part) =>
        part.type === "text"
          ? part.content
          : [part.kind, part.name, part.jobId, part.args, part.status, part.result].concat(
              part.children?.length ? [parts(part.children)] : [],
            ),
      )
    const shown = () =>
      chat.messagesByTab.root.map((row) => [row.role, row.parts ? parts(row.parts) : row.content])
    const read = vi.spyOn(terrariumAPI, "getHistoryPage")
    const busy = { is_processing: true, live: { position: 9, text: "five", ...turn } }

    read.mockResolvedValueOnce(page(records, { older: false, ...busy }))
    await chat.initHistoryPage("root")
    const whole = shown()
    expect(whole).toHaveLength(3)
    for (let cut = 1; cut < records.length; cut += 1) {
      for (const [lower, ready] of [
        [0, false],
        [0, true],
        [Math.max(0, cut - 3), true],
      ]) {
        chat.messagesByTab.root = []
        read.mockReset()
        read.mockResolvedValueOnce(page(records.slice(cut), { before: "b2", ...busy }))
        read.mockResolvedValueOnce(
          page(records.slice(lower, cut), { before: "b1", older: lower > 0 }),
        )
        if (lower > 0) read.mockResolvedValueOnce(page(records.slice(0, lower), { older: false }))
        await chat.initHistoryPage("root")
        while (chat.historyPageByTab.root.hasOlder) {
          await chat.prefetchOlderHistory("root")
          if (ready) await chat.readyOlderHistory("root", async () => {})
          expect(chat.materializeOlderHistory("root").applied).toBe(true)
        }
        expect([cut, lower, ready, shown()]).toEqual([cut, lower, ready, whole])
      }
    }
  })

  it("shows an older page that was made ready early as it is by the time it is put in", async () => {
    const ask = (id, turn, branch, content) =>
      event(id, "user_message", { turn_index: turn, branch_id: branch, content })
    const answer = (id, turn, branch, content) =>
      event(id, "text_chunk", { turn_index: turn, branch_id: branch, content })
    const older = [
      ask(1, 1, 1, "first"),
      answer(2, 1, 1, "one way"),
      ask(3, 1, 2, "first"),
      answer(4, 1, 2, "another way"),
      event(5, "compact_start", {
        turn_index: 1,
        branch_id: 2,
        compact_round: 1,
        content: undefined,
      }),
    ]
    const newest = [ask(20, 2, 1, "second"), answer(21, 2, 1, "yes")]
    const later = [ask(30, 3, 1, "third")]
    const read = vi.spyOn(terrariumAPI, "getHistoryPage")
    /** Load the newest page and make the older one ready, then `meanwhile` before it is put in. */
    async function open(ready, meanwhile) {
      read.mockReset()
      chat.messagesByTab.root = []
      delete chat.branchViewByTab.root
      read.mockResolvedValueOnce(page(newest, { compacting: false }))
      read.mockResolvedValueOnce(page(older, { older: false }))
      await chat.initHistoryPage("root")
      await chat.prefetchOlderHistory("root")
      if (ready) await chat.readyOlderHistory("root", async () => {})
      await meanwhile?.()
      expect(chat.materializeOlderHistory("root").applied).toBe(true)
      return JSON.stringify(chat.messagesByTab.root)
    }
    const more = async () => {
      read.mockResolvedValueOnce(page(later, { after: "a40", compacting: false }))
      await chat.refreshHistoryHead("root")
    }
    const otherBranch = () => (chat.branchViewByTab.root = { 1: 1 })
    for (const [meanwhile, words] of [
      [null, "another way"],
      [more, "third"],
      [otherBranch, "one way"],
    ]) {
      const plain = await open(false, meanwhile)
      expect(plain).toContain(words)
      expect(plain).not.toContain('"status":"running"')
      expect(await open(true, meanwhile)).toBe(plain)
    }
  })

  describe("joining a history read to the live stream", () => {
    const turn = { turn_index: 5, branch_id: 1 }
    const live = (position, text = "") => ({ live: { position, text, ...turn } })
    const text = (content, log_position) => ({
      type: "text",
      source: "root",
      content,
      log_position,
      ...turn,
    })
    const tool = (kind, job_id, log_position) => ({
      type: "activity",
      activity_type: kind,
      source: "root",
      name: "read",
      job_id,
      log_position,
      ...turn,
    })
    const shown = () =>
      chat.messagesByTab.root.map((row) =>
        row.parts ? row.parts.map((part) => part.content ?? `#${part.jobId}`) : row.content,
      )
    const stored = (extra) =>
      page(
        [
          event(20, "user_message", turn),
          event(21, "text_chunk", { ...turn, content: "one", chunk_seq: 0 }),
          event(22, "tool_call", { ...turn, name: "read", call_id: "a", args: {} }),
        ],
        { is_processing: true, live_job_ids: ["a"], ...extra },
      )

    it("drops the frames the read already holds and continues the open reply", async () => {
      vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValueOnce(stored(live(30, "two ")))
      await chat._loadHistory("root")
      expect(shown()).toEqual(["20", ["one", "#a", "two "]])
      // Sent before the read, delivered after it.
      for (const frame of [text("one", 27), tool("tool_start", "a", 28), text("two ", 30)])
        chat._onMessage(frame)
      expect(shown()).toEqual(["20", ["one", "#a", "two "]])
      chat._onMessage(text("three", 31))
      chat._onMessage(tool("tool_start", "b", 32))
      chat._onMessage(text("four", 33))
      expect(shown()).toEqual(["20", ["one", "#a", "two three", "#b", "four"]])
    })

    it("shows a reply once after a reconnect while its first text is still unstored", async () => {
      const head = [
        event(20, "user_message", turn),
        event(21, "assistant_round_start", { ...turn, content: undefined }),
      ]
      const busy = { is_processing: true }
      vi.spyOn(terrariumAPI, "getHistoryPage")
        .mockResolvedValueOnce(page(head, { ...busy, ...live(30, "one ") }))
        .mockResolvedValueOnce(page([], { ...busy, ...live(40, "one two three ") }))
      await chat._loadHistory("root")
      chat._onMessage(text("two ", 31))
      expect(shown()).toEqual(["20", ["one two "]])
      // The socket dropped here; the new one starts with the whole open text.
      await chat._loadHistory("root")
      chat._onMessage(text("one two three ", 39))
      chat._onMessage(text("four", 41))
      expect(shown()).toEqual(["20", ["one two three four"]])
    })

    it("shows every frame when the server sends no position", async () => {
      vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValueOnce(stored())
      await chat._loadHistory("root")
      chat._onMessage(text("two", undefined))
      expect(shown()).toEqual(["20", ["one", "#a", "two"]])
    })

    it("still ends the turn from a frame the read already covers", async () => {
      vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValueOnce(stored(live(30)))
      await chat._loadHistory("root")
      chat._onMessage({ type: "processing_end", source: "root", log_position: 30, ...turn })
      expect(chat.processingByTab.root).toBe(false)
    })

    it("leaves unstored text of another branch than the one shown out", async () => {
      vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValueOnce(
        stored({ live: { position: 30, text: "other", turn_index: 5, branch_id: 2 } }),
      )
      chat.branchViewByTab.root = { 5: 1 }
      await chat._loadHistory("root")
      expect(shown()).toEqual(["20", ["one", "#a"]])
    })

    it("tells whether the running turn is loaded from its start", async () => {
      const read = vi.spyOn(terrariumAPI, "getHistoryPage")
      read.mockResolvedValueOnce(page([event(21, "text", turn)], { is_processing: true }))
      await chat.initHistoryPage("root")
      expect(chat.historyHoldsNewestTurn("root")).toBe(false)
      read.mockResolvedValueOnce(
        page([event(19, "user_message", turn), event(20, "processing_start", turn)], {
          before: "b19",
        }),
      )
      await chat.prefetchOlderHistory("root")
      chat.materializeOlderHistory("root")
      expect(chat.historyHoldsNewestTurn("root")).toBe(true)
    })
  })

  it("ends the row of a compaction that was killed, and no other", async () => {
    const start = (id) => event(id, "compact_start", { round: 1, content: undefined })
    const api = vi.spyOn(terrariumAPI, "getHistoryPage")
    const compactions = () =>
      chat.messagesByTab.root
        .filter((row) => row.role === "compact")
        .map((row) => (row.status === "skipped" ? row.reason : row.status))

    api.mockResolvedValueOnce(page([start(20)], { compacting: true }))
    await chat._loadHistory("root")
    expect(compactions()).toEqual(["running"])
    // KT was killed and is back: nothing in its session tells an end.
    api.mockResolvedValueOnce(page([event(21, "user_message")], { compacting: false }))
    await chat._loadHistory("root")
    expect(compactions()).toEqual(["cancelled"])
    api.mockResolvedValueOnce(page([start(22)], { compacting: true }))
    await chat._loadHistory("root")
    expect(compactions()).toEqual(["running"])
    const end = event(23, "compact_complete", { round: 1, summary: "S", content: undefined })
    api.mockResolvedValueOnce(page([end], { compacting: false }))
    await chat._loadHistory("root")
    expect(compactions()).toEqual(["done"])
  })

  it("treats live job ids as authoritative and retains result-first tools across page boundaries", async () => {
    // The replayed job predates the next live-job snapshot, even within one clock tick.
    const call = event(20, "tool_call", { name: "read", call_id: "job", args: {}, ts: 1 })
    const api = vi
      .spyOn(terrariumAPI, "getHistoryPage")
      .mockResolvedValueOnce(page([call], { live_job_ids: ["job"], is_processing: true }))
      .mockResolvedValueOnce(page([], { live_job_ids: [] }))
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root[0].parts[0].status).toBe("running")
    expect(chat.runningJobs.job).toBeDefined()
    await chat.refreshHistoryHead("root")
    expect(chat.messagesByTab.root[0].parts[0].status).toBe("interrupted")
    expect(chat.runningJobs.job).toBeUndefined()
    expect(chat.processingByTab.root).toBe(false)
    chat.eventsByTab.root.push(
      event(25, "tool_call", { name: "read", call_id: "new-job", args: {}, ts: 2 }),
    )
    chat._rebuildMessages("root")
    expect(
      chat.messagesByTab.root.flatMap((m) => m.parts || []).find((p) => p.jobId === "new-job")
        .status,
    ).toBe("running")
    expect(
      chat.messagesByTab.root.flatMap((m) => m.parts || []).find((p) => p.jobId === "job").status,
    ).toBe("interrupted")
    api.mockResolvedValueOnce(
      page([event(21, "tool_result", { name: "read", call_id: "job", output: "done" })]),
    )
    api.mockResolvedValueOnce(page([call], { older: false }))
    await chat.initHistoryPage("root")
    expect(chat.messagesByTab.root[0].parts[0].result).toBe("done")
    await chat.prefetchOlderHistory("root")
    chat.materializeOlderHistory("root")
    expect(
      chat.messagesByTab.root.flatMap((m) => m.parts || []).filter((p) => p.type === "tool"),
    ).toHaveLength(1)
    expect(chat.messagesByTab.root[0]._historyKeys).toEqual(["e:20", "e:21"])
    api.mockResolvedValueOnce(page([call], { live_job_ids: ["job"], is_processing: true }))
    await chat.initHistoryPage("root")
    let cursor = 100
    api.mockImplementation(async () => {
      const result = page([event(cursor++)], { after: `a${cursor}` })
      result.history_page.has_newer = true
      return result
    })
    const attention = chat.attentionByTab.root
    expect((await chat.refreshHistoryHead("root")).catchingUp).toBe(true)
    expect(chat.messagesByTab.root[0].parts[0].status).toBe("running")
    expect(chat.runningJobs.job).toBeDefined()
    expect(chat.processingByTab.root).toBe(true)
    expect(chat.attentionByTab.root).toBe(attention)
    expect(chat.historyPageByTab.root.hasNewer).toBe(true)

    const branches = [1, 2].map((branch) =>
      event(600 + branch, "tool_call", {
        turn_index: 20,
        branch_id: branch,
        name: "build",
        job_id: `branch-${branch}`,
        ts: 1,
        args: {},
      }),
    )
    const both = ["branch-1", "branch-2"]
    chat.branchViewByTab.root = { 20: 1 }
    api.mockResolvedValueOnce(page(branches, { live_job_ids: both, older: false }))
    await chat.initHistoryPage("root")
    expect(chat.runningJobCountForTab("root")).toBe(2)
    expect(chat.runningJobs["branch-2"].startedAt).toBe(1000)
    expect(
      chat.messagesByTab.root
        .flatMap((m) => m.parts || [])
        .filter((p) => p.type === "tool")
        .map((p) => p.jobId),
    ).toEqual(["branch-1"])
    expect(chat.selectBranch(20, 2, "root")).toBe(true)
    expect(chat.runningJobCountForTab("root")).toBe(2)
    expect(
      chat.messagesByTab.root
        .flatMap((m) => m.parts || [])
        .filter((p) => p.type === "tool")
        .map((p) => p.jobId),
    ).toEqual(["branch-2"])
    api.mockResolvedValueOnce(page([], { live_job_ids: both, older: false }))
    await chat.refreshHistoryHead("root")
    expect(chat.runningJobCountForTab("root")).toBe(2)
    expect(chat.runningJobs["branch-2"].startedAt).toBe(1000)
    api.mockResolvedValueOnce(page([], { live_job_ids: ["branch-2"], older: false }))
    await chat.refreshHistoryHead("root")
    expect(chat.runningJobCountForTab("root")).toBe(1)
    expect(chat.runningJobs["branch-2"].startedAt).toBe(1000)
    expect(chat.selectBranch(20, 1, "root")).toBe(true)
    expect(chat.runningJobCountForTab("root")).toBe(1)
    expect(
      chat.messagesByTab.root
        .flatMap((m) => m.parts || [])
        .filter((p) => p.type === "tool")
        .map((p) => [p.jobId, p.status]),
    ).toEqual([["branch-1", "interrupted"]])
    api.mockResolvedValueOnce(page([], { live_job_ids: [], older: false }))
    await chat.refreshHistoryHead("root")
    expect(chat.runningJobCountForTab("root")).toBe(0)

    api.mockResolvedValueOnce(page([], { live_job_ids: ["outside-page"], older: true }))
    const observed = []
    const stop = subscribeAttention(() => observed.push(workForScope("s1")))
    try {
      await chat.initHistoryPage("root")
    } finally {
      stop()
    }
    expect(observed.length).toBeGreaterThan(0)
    expect(
      observed.every((work) => work.busy && work.status === "running" && work.started === 0),
    ).toBe(true)
    expect(chat.runningJobCountForTab("root")).toBe(1)
    expect(workForScope("s1")).toMatchObject({ busy: true, status: "running", started: 0 })
    api.mockResolvedValueOnce(
      page(
        [
          event(800, "tool_call", { name: "build", job_id: "outside-page", ts: 2, args: {} }),
          event(801, "tool_result", { name: "build", job_id: "other-job", output: "other result" }),
        ],
        { live_job_ids: ["outside-page"], older: false },
      ),
    )
    await chat.initHistoryPage("root")
    expect(chat.runningJobCountForTab("root")).toBe(1)
    expect(chat.runningJobs["outside-page"].name).toBe("build")
    expect(chat.runningJobs["outside-page"].startedAt).toBe(2000)
    const rendered = chat.messagesByTab.root
      .flatMap((m) => m.parts || [])
      .filter((p) => p.type === "tool")
    expect(rendered.map((p) => [p.jobId, p.status, p.result])).toEqual([
      ["outside-page", "running", ""],
      ["other-job", "done", "other result"],
    ])
    api.mockResolvedValueOnce(page([], { live_job_ids: [], older: false }))
    await chat.initHistoryPage("root")
    expect(chat.runningJobCountForTab("root")).toBe(0)
    expect(workForScope("s1").busy).toBe(false)
  })
})

describe("a conversation that goes on for hours", () => {
  // A server with `total` messages, whose cursors name the record they stand at.
  let total
  const said = () => (chat.messagesByTab.root || []).map((m) => Number(m.content))
  const all = (from, to) => Array.from({ length: to - from }, (_, i) => from + i)
  beforeEach(async () => {
    total = 400
    vi.spyOn(terrariumAPI, "getHistoryPage").mockImplementation(async (_graph, _tab, query) => {
      const [from, to] =
        query.after != null
          ? [Number(query.after) + 1, Math.min(total, Number(query.after) + 1 + query.limit)]
          : [
              Math.max(0, Number(query.before ?? total) - query.limit),
              Number(query.before ?? total),
            ]
      const read = page(
        all(from, to).map((id) => event(id)),
        {
          before: to > from ? String(from) : null,
          after: to > from ? String(to - 1) : null,
          older: from > 0,
        },
      )
      read.history_page.has_newer = to < total
      return read
    })
    await chat.initHistoryPage("root")
  })
  async function goOn(turns) {
    for (let turn = 0; turn < turns; turn += 1) {
      total += 100
      await chat._resyncHistory("root")
    }
  }

  it("holds its newest part, and the rest comes back page by page", async () => {
    await goOn(30)
    expect(said().length).toBeLessThanOrEqual(1200)
    expect(said()).toEqual(all(total - said().length, total))
    expect(chat.eventsByTab.root.length).toBeLessThanOrEqual(1200)
    while (chat.historyPageByTab.root.hasOlder) {
      await chat.prefetchOlderHistory("root")
      expect(chat.materializeOlderHistory("root").applied).toBe(true)
    }
    expect(said()).toEqual(all(0, total))
  })

  it("keeps what somebody reads or left above its end", async () => {
    let above = true
    const end = noteView(chat, { tab: () => "root", above: () => above, few: () => true })
    await goOn(12)
    expect(said()).toEqual(all(0, total))
    end()
    chatViewState(chat).places.set("instance:root", { id: "e:3", offset: 0 })
    await goOn(1)
    expect(said()).toEqual(all(0, total))
    chatViewState(chat).places.clear()
    await goOn(1)
    expect(said().length).toBeLessThanOrEqual(1200)
  })
})

describe("paged branch resync compatibility", () => {
  it("preserves loaded older pages and cursors when the real helper returns one page", async () => {
    const older = Array.from({ length: 11 }, (_, i) => event(i + 1))
    older[10] = event(11, "token_usage", { total_tokens: 7 })
    const newest = Array.from({ length: 400 }, (_, i) => event(i + 12))
    const promoted = event(412, "user_message", {
      turn_index: 411,
      branch_id: 2,
      content: "edited",
    })
    const usage = event(413, "token_usage", { turn_index: 411, branch_id: 2, total_tokens: 19 })
    let changed = false
    vi.spyOn(api, "get").mockImplementation(async (_url, { params }) => {
      if (params.before === "b12")
        return { data: page(older, { before: "b1", after: "a11", older: false }) }
      if (params.after === "a411")
        return { data: page(changed ? [promoted, usage] : [], { before: "b412", after: "a413" }) }
      return {
        data: page(changed ? [...newest.slice(2), promoted, usage] : newest, {
          before: changed ? "b13" : "b12",
          after: changed ? "a412" : "a411",
        }),
      }
    })
    await chat._loadHistory("root")
    await chat.prefetchOlderHistory("root")
    chat.materializeOlderHistory("root")
    expect(chat.eventsByTab.root).toHaveLength(411)
    chat.branchViewByTab.root = { 411: 2 }
    chat._branchResyncPendingByTab.root = { active: true, expectedBranchByTurn: { 411: 2 } }
    changed = true
    expect(await chat._resyncHistory("root")).toBe(true)
    expect(chat.eventsByTab.root).toHaveLength(413)
    expect(content(chat)).toContain("1")
    expect(content(chat)).toContain("edited")
    expect(chat.tokenUsage.root.total).toBe(26)
    expect(chat.historyPageByTab.root).toMatchObject({ historyId: "h1", hasOlder: false })
    expect(chat.tokenUsage.root.partial).toBe(false)
    expect(chat._branchResyncPendingByTab.root).toBeUndefined()
  })

  it("retains older-page availability and partial totals after a paged full resync", async () => {
    const newest = Array.from({ length: 400 }, (_, i) => event(i + 12))
    vi.spyOn(api, "get").mockResolvedValueOnce({ data: page(newest) })
    expect(await chat._resyncHistory("root", { full: true })).toBe(true)
    expect(chat.historyPageByTab.root).toMatchObject({ historyId: "h1", hasOlder: true })
    expect(chat.tokenUsage.root.partial).toBe(true)
    vi.mocked(api.get).mockResolvedValueOnce({
      data: page([event(1)], { before: "b1", after: "a1", older: false }),
    })
    await chat.prefetchOlderHistory("root")
    expect(chat.materializeOlderHistory("root").applied).toBe(true)
    expect(content(chat)).toContain("1")
  })
})

it("does not apply a paged branch resync after its owner is superseded", async () => {
  let finish
  vi.spyOn(api, "get")
    .mockResolvedValueOnce({ data: page([event(1)], { before: "b1", after: "a1", older: false }) })
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finish = resolve
        }),
    )
  await chat._loadHistory("root")
  const owner = chat._branchOpOwner("root")
  chat._branchResyncPendingByTab.root = { active: true, expectedBranchByTurn: { 1: 2 } }
  const resync = chat._resyncHistory("root", { branchOwner: owner })
  await vi.waitFor(() => expect(finish).toBeTypeOf("function"))
  chat._branchOpOwner("root")
  finish({
    data: page([event(2, "user_message", { turn_index: 1, branch_id: 2, content: "stale" })]),
  })
  expect(await resync).toBe(false)
  expect(content(chat)).toEqual(["1"])
})

it("keeps optimistic messages until the expected branch arrives in paged history", async () => {
  vi.spyOn(api, "get")
    .mockResolvedValueOnce({ data: page([event(1)], { before: "b1", after: "a1", older: false }) })
    .mockResolvedValueOnce({ data: page([], { after: "a1" }) })
    .mockResolvedValueOnce({
      data: page([event(2, "user_message", { turn_index: 1, branch_id: 2, content: "persisted" })]),
    })
  await chat._loadHistory("root")
  chat.branchViewByTab.root = { 1: 2 }
  chat.messagesByTab.root = [{ role: "user", content: "optimistic" }]
  chat._branchResyncPendingByTab.root = { active: true, expectedBranchByTurn: { 1: 2 } }
  expect(await chat._resyncHistory("root")).toBe(true)
  expect(content(chat)).toEqual(["optimistic"])
  expect(chat._branchResyncPendingByTab.root.active).toBe(true)
  expect(await chat._resyncHistory("root")).toBe(true)
  expect(content(chat)).toEqual(["persisted"])
  expect(chat._branchResyncPendingByTab.root).toBeUndefined()
})

it("files startup output between turns outside the user branch in paged history", async () => {
  const turn = (base, turnIndex, text) => [
    event(base, "user_input", { turn_index: turnIndex, branch_id: 1, content: `u${turnIndex}` }),
    event(base + 1, "user_message", {
      turn_index: turnIndex,
      branch_id: 1,
      content: `u${turnIndex}`,
    }),
    event(base + 2, "processing_start", { turn_index: turnIndex, branch_id: 1 }),
    event(base + 3, "text_chunk", {
      turn_index: turnIndex,
      branch_id: 1,
      content: text,
      chunk_seq: 0,
    }),
    event(base + 4, "processing_end", { turn_index: turnIndex, branch_id: 1 }),
  ]
  const outside = { turn_index: undefined, branch_id: undefined }
  const startup = [
    event(10, "processing_start", outside),
    event(11, "text_chunk", { ...outside, content: "boot", chunk_seq: 0 }),
    event(12, "processing_end", outside),
  ]
  vi.spyOn(terrariumAPI, "getHistoryPage").mockResolvedValueOnce(
    page([...turn(1, 1, "one"), ...startup, ...turn(20, 2, "two")], { older: false }),
  )
  await chat.initHistoryPage("root")
  const replies = chat.messagesByTab.root.filter((m) => m.role === "assistant")
  expect(replies.map((m) => [m.parts[0].content, m.turnIndex, m.branchId])).toEqual([
    ["one", 1, 1],
    ["boot", undefined, undefined],
    ["two", 2, 1],
  ])
})
