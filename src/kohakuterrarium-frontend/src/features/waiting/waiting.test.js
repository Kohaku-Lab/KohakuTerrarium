import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

const api = vi.hoisted(() => ({ listOpen: vi.fn(async () => []) }))
vi.mock("@/platform/api/api", () => ({ sessionAPI: api }))
vi.mock("element-plus", () => ({ ElMessage: { error: vi.fn() } }))

import { ElMessage } from "element-plus"

import {
  clearAttentionRegistry,
  createAttentionState,
  publishAttention,
} from "@/state/attention/attention"
import { reduceAttention } from "@/state/attention/attention"
import { useChatStore } from "@/features/chat/store/chat"
import { setAppMode } from "@/state/tabs/useAppMode"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useTabsStore } from "@/state/tabs/tabs"
import TabItem from "@/features/shell/tabs/strip/TabItem.vue"

import {
  approvalOf,
  confirmWords,
  askOf,
  callText,
  excerptOf,
  pathEnd,
  promptSummary,
  waitLine,
} from "@/state/waiting/approval"
import { isPatient } from "@/features/questions/model"
import { askedAt, openCount, waitingItems } from "./model"
import { creaturesOf, shownWho } from "@/state/waiting/shownWho"
import { isOpenPrompt } from "@/features/questions/open"
import PromptTitle from "./PromptTitle.vue"
import WaitingPill from "./WaitingPill.vue"
import WaitingRow from "./WaitingRow.vue"
import { useShowsSession } from "./shownBeside"
import { _resetWaitingForTests, useWaiting } from "./useWaiting"

const OPTIONS = [{ id: "allow_once" }, { id: "allow_session" }, { id: "deny" }]
const ask = (eventId, args, extra = {}) => ({
  role: "ui_event",
  uiEventType: "confirm",
  eventId,
  interactive: true,
  payload: { tool: "bash", args, options: OPTIONS, ...extra },
})
const arg = (value, name = "command") => ({ name, value })

describe("an approval as the phone shows it", () => {
  it("shows a lone value as it is and names several", () => {
    expect(callText([arg("ls")])).toBe("ls")
    expect(callText([arg("a.sh", "path"), arg("one\ntwo", "content")])).toBe(
      "path: a.sh\ncontent:\n  one\n  two",
    )
  })

  it("is long when it has over 8 lines, is very long or was cut", () => {
    const long = (value, extra) => approvalOf(ask("e", [arg(value)], extra)).long
    expect(long(Array(8).fill("x").join("\n"))).toBe(false)
    expect(long(Array(9).fill("x").join("\n"))).toBe(true)
    expect(long("x".repeat(601))).toBe(true)
    expect(long("ls", { truncated: true })).toBe(true)
  })

  it("is cut in the middle for a card: its first and last lines, and no end that is not known", () => {
    const excerpt = (value, extra) => excerptOf(approvalOf(ask("e", [arg(value)], extra)))
    const lines = Array.from({ length: 20 }, (_, i) => `step ${i + 1}`)
    expect(excerpt(lines.join("\n"))).toEqual({
      head: "step 1\nstep 2\nstep 3\nstep 4",
      tail: "step 19\nstep 20",
    })
    const { head, tail } = excerpt(`start ${"x".repeat(800)} && rm -rf docs`)
    expect([head.startsWith("start x"), head.endsWith("…"), head.length]).toEqual([true, true, 201])
    expect([tail.startsWith("…"), tail.endsWith("&& rm -rf docs"), tail.length]).toEqual([
      true,
      true,
      131,
    ])
    expect(excerpt("ls", { truncated: true })).toEqual({ head: "ls", tail: "" })
  })

  it("is not made of a question that lacks the call or an answer", () => {
    expect(approvalOf(ask("e", undefined))).toBeNull()
    expect(approvalOf(ask("e", [arg("ls")], { options: [{ id: "deny" }] }))).toBeNull()
    expect(approvalOf({ uiEventType: "ask_text", payload: { prompt: "Name?\nfor it" } })).toBeNull()
    expect(promptSummary({ uiEventType: "ask_text", payload: { prompt: "Name?\nfor it" } })).toBe(
      "Name?",
    )
    expect(
      approvalOf(ask("e", [arg("ls")], { options: OPTIONS.slice(0, 1).concat(OPTIONS[2]) })).always,
    ).toBeNull()
  })
})

describe("what an answer for the session covers", () => {
  const t = (key, params) => [key, params?.tool].filter(Boolean).join(" ")
  const words = (extra) =>
    confirmWords(ask("e", [arg("x")], extra).payload, t).options.map(({ label }) => label)

  it.each([
    [{}, "bash"],
    [{ tool: "browser_act", always: "browser_*" }, "touch.ask.allBrowser"],
    [{ tool: "group_add_node" }, "touch.ask.allAdding"],
    [{ tool: "multi_edit", always: "change_files" }, "touch.ask.allFiles"],
    [{ tool: "mine_a", always: "mine_*" }, "mine_*"],
    [{ at: "Shed" }, "bash (Shed)"],
    [{ at: "Sh\u202eed" }, "bash (Sh[U+202E]ed)"],
  ])("is said on that answer alone: %o", (extra, covers) => {
    const [once, always, deny] = words(extra)
    expect(always).toBe(`touch.ask.always ${covers}`)
    expect(`${once} ${deny}`).not.toContain(covers === "bash" ? "browser" : covers)
  })
})

describe("what a call does, in words", () => {
  const t = (key, params = {}) => [key.split(".").at(-1), params.what].filter(Boolean).join(" ")
  const page = [arg("C:\\r\\menu.html", "path"), arg("<h1>", "content")]

  it.each([
    ["write", page, "write menu.html", "coder · write menu.html"],
    ["multi_edit", page, "change menu.html", "coder · change menu.html"],
    ["bash", [arg("ls -a")], "command", "coder · bash: ls -a"],
    ["group_add_node", [arg("cook", "name")], "addCreature cook", "coder · addCreature cook"],
    ["group_add_node", [arg("@b/x", "config_path")], "", "coder · group_add_node: @b/x"],
    ["mcp_call", [arg("post", "tool")], "", "coder · mcp_call: post"],
  ])("%s is asked about by what it does", (tool, args, does, line) => {
    const message = ask("e", args, { tool })
    const { prompt } = confirmWords(message.payload, t)
    expect(prompt).toBe(does ? `allowThat ${does}` : "allowTool")
    expect(waitLine({ who: "coder", message }, "Nightly", t)).toBe(line)
  })

  it("knows the file from the server's list, and takes no other text for one", () => {
    const line = (text) =>
      waitLine({ who: "a", message: null, asked: { tool: "write", text } }, "a", t)
    expect(line("docs/menu.html")).toBe("write menu.html")
    expect(line("Dear all")).toBe("write: Dear all")
    const asked = { tool: "group_add_node", text: "@b/x", args: [arg("cook", "name")] }
    expect(waitLine({ who: "a", message: null, asked }, "a", t)).toBe("addCreature cook")
  })
})

describe("what is asked, in one line", () => {
  const t = (key, params) => (params ? `${params.who} waits for you` : "waits for you")
  const asked = { tool: "bash", subagent: "", text: "rm -rf build" }

  it("is the same from the question itself and from the server's list", () => {
    const loaded = { who: "coder", message: ask("e", [arg("\nrm -rf build\nls")]) }
    expect(askOf(loaded)).toMatchObject(asked)
    expect(askOf({ who: "coder", message: null, asked })).toEqual(asked)
    expect(askOf({ who: "coder", message: null })).toBeNull()
  })

  it("names of a call with several values the first, without its label", () => {
    const item = { who: "coder", message: ask("e", [arg("a.md", "path"), arg("hi", "content")]) }
    expect(waitLine(item, "coder", t)).toBe("bash: a.md")
  })

  it("has the whole first step of a list", () => {
    const steps = "- kind: click\n  ref: e5 “Pay now”\n- kind: press\n  key: Enter"
    const item = { who: "coder", message: ask("e", [arg(steps, "actions")]) }
    expect(waitLine(item, "coder", t)).toBe("bash: kind: click, ref: e5 “Pay now”")
  })

  it("names who asks only where the name is not shown already", () => {
    const item = { who: "coder", message: null, asked }
    expect(waitLine(item, "Nightly", t)).toBe("coder · bash: rm -rf build")
    expect(waitLine(item, "coder", t)).toBe("bash: rm -rf build")
    expect(waitLine({ who: "coder" }, "Nightly", t)).toBe("coder waits for you")
    expect(waitLine({ who: "coder" }, "coder", t)).toBe("Waits for you")
  })

  it("shows the end of a long folder", () => {
    expect(pathEnd("/srv/app")).toBe("/srv/app")
    expect(pathEnd("C:\\Users\\someone\\work\\projects\\terrarium\\worktrees\\phone")).toBe(
      "…\\projects\\terrarium\\worktrees\\phone",
    )
    expect(pathEnd("/專案/" + "很".repeat(18) + "/前端")).toBe("…/前端")
    expect(pathEnd("/" + "x".repeat(60))).toBe("…/" + "x".repeat(60))
  })
})

describe("what waits", () => {
  const chat = {
    _instanceGraphId: "g1",
    _rootSourceName: "lead",
    messagesByTab: { root: [ask("e1", [arg("ls")]), { ...ask("e0", []), replied: true }] },
  }
  const chatOf = () => chat
  const row = (id, waiting, at = 5) => ({ runtime_id: id, waiting, _receivedAt: at })

  it("lists the open questions of followed conversations by creature name, never by the key root", () => {
    const items = waitingItems({ targets: [{ scope: "s", tab: "root" }], rows: [], chatOf })
    expect(items.map((i) => [i.key, i.who, i.sessionId])).toEqual([["e1", "lead", "g1"]])
  })

  it("adds who waits elsewhere, and nobody twice", () => {
    const items = waitingItems({
      targets: [{ scope: "s", tab: "root" }],
      rows: [
        {
          ...row("g1", ["lead", "coder"]),
          asks: [{ creature: "coder", tool: "", text: "Which?" }],
        },
        row("g2", ["solo"]),
      ],
      chatOf,
    })
    expect(items.map((i) => i.asked?.text)).toEqual([undefined, "Which?", undefined])
    expect(items.map((i) => [i.sessionId, i.who, !!i.message])).toEqual([
      ["g1", "lead", true],
      ["g1", "coder", false],
      ["g2", "solo", false],
    ])
  })

  it("names the creature that Studio makes, and still knows who asks", () => {
    const asks = [{ creature: "keeper", tool: "", text: "Which tea?" }]
    const [item] = waitingItems({
      targets: [],
      rows: [{ ...row("g3", ["keeper"]), asks, called: { keeper: "tea-friend" } }],
      chatOf,
    })
    expect(item.who).toBe("keeper")
    expect(waitLine(item, "", (key) => key)).toBe("tea-friend · Which tea?")
    expect(waitLine(item, "tea-friend", (key) => key)).toBe("Which tea?")
  })

  it("says which generation asks when two of one creature are compared", () => {
    const at = new Date().toISOString()
    const side = (id, now) => ({
      ...row(id, ["tea-friend"]),
      asks: [{ creature: "tea-friend", tool: "", text: "How strong?" }],
      called: { "tea-friend": "tea-friend" },
      generation: { id, at, by: "keeper", why: "Rather a fish", now },
    })
    const items = waitingItems({ targets: [], rows: [side("g4", true), side("g5", false)], chatOf })
    const lines = items.map((item) => waitLine(item, "", (key) => key))
    expect(lines).toContain("tea-friend · raise.compare.now · Rather a fish · How strong?")
    expect(new Set(lines).size).toBe(2)
  })

  it("has the newest first of those nobody stands still for", () => {
    const asked = (id, at) => ({ creature: "solo", id, text: id, asked_at: at })
    const waits = { creature: "lead", tool: "", text: "held" }
    const rows = [
      { ...row("g1", ["lead"]), asks: [waits] },
      { ...row("g2", []), questions: [asked("q_1-1", 100), asked("q_2-1", 300)] },
      { ...row("g3", []), questions: [asked("q_3-1", 200)] },
    ]
    const items = waitingItems({ targets: [], rows, chatOf })
    expect(items.map((i) => i.asked.text)).toEqual(["held", "q_2-1", "q_3-1", "q_1-1"])
  })

  it("has the server's words for a question whose conversation is not loaded", () => {
    const targets = [{ scope: "s", tab: "coder" }]
    const rows = [{ ...row("g1", ["coder"]), asks: [{ creature: "coder", text: "Which?" }] }]
    const [item, ...more] = waitingItems({ targets, rows, chatOf })
    expect([item.asked.text, item.scope, more.length]).toEqual(["Which?", "s", 0])
  })

  it("has what a machine that is away asks from the page or the server, each once", () => {
    const away = { ...chat, machineAwayAt: (tab) => (tab === "root" ? "desk" : "") }
    const targets = [{ scope: "s", tab: "root" }]
    const asked = (id, who) => ({ creature: who, id, tool: "bash", wait: true, away_at: "desk" })
    const rows = [
      { ...row("g1", ["coder"]), is_live: true, questions: [asked("e1", "lead")] },
      { saved_name: "s2", is_live: false, questions: [asked("e2", "solo")], _receivedAt: 5 },
    ]
    const itemsOf = (one, answered) =>
      waitingItems({ targets, rows, chatOf: () => one, answered }).map((i) => [
        i.sessionId,
        i.who,
        i.awayAt || "",
        !!i.message,
        isPatient(i),
      ])
    const others = [
      ["g1", "coder", "", false, false],
      ["s2", "solo", "desk", false, false],
    ]
    expect(itemsOf(away)).toEqual([["g1", "lead", "desk", true, false], ...others])
    // Its conversation is not loaded yet, or it has an answer that waits.
    const unread = { ...away, messagesByTab: {} }
    expect(itemsOf(unread)).toHaveLength(3)
    expect(itemsOf(unread)).toContainEqual(["g1", "lead", "desk", false, false])
    expect(itemsOf(unread, (item) => item.asked?.id === "e1")).toEqual(others)
  })

  it.each([
    ["_host", ""],
    ["desk", "desk"],
  ])("has the machine of a creature on %s as %j", (home_node, machine) => {
    setActivePinia(createPinia())
    const open = { ...chat, machineOfTab: () => machine }
    const rows = [{ ...row("g2", ["solo"]), creatures: [{ name: "solo", home_node }] }]
    const targets = [{ scope: "s", tab: "root" }]
    const items = waitingItems({ targets, rows, chatOf: () => open })
    expect(items.map((i) => [i.who, i.machine])).toEqual([
      ["lead", machine],
      ["solo", machine],
    ])
    const title = mount(PromptTitle, { props: { item: items[0], wrap: true } })
    expect(title.text().includes("desk")).toBe(!!machine)
  })

  it("drops a creature from a list that is older than its answer", () => {
    const at = (time, readAt) => {
      const rows = [row("g1", ["lead"], time)]
      return waitingItems({ targets: [], rows, chatOf, settledAt: () => 10, readAt })
    }
    expect(at(10)).toEqual([])
    expect(at(11)).toHaveLength(1)
    // It asked again at once: the row stays the same, and the next list says that it holds.
    expect(at(9, 11)).toHaveLength(1)
  })

  it("counts every open question of a session that is not open here", () => {
    const rows = [
      { ...row("g1", ["lead", "coder"]), asks: [{ creature: "coder", text: "Which?", count: 3 }] },
      row("g2", ["solo"]),
    ]
    const items = waitingItems({ targets: [{ scope: "s", tab: "root" }], rows, chatOf })
    expect(items).toHaveLength(3)
    expect(openCount(items)).toBe(1 + 3 + 1)
  })

  it("keeps a question that a creature stands still for since a restart, with its time", () => {
    const asked = { creature: "coder", id: "q", text: "Which?", wait: true, asked_at: 60 }
    const live = { ...row("g1", []), is_live: true, questions: [asked] }
    const of = (one) => waitingItems({ targets: [], rows: [one], chatOf })
    const [item] = of(live)
    expect([isPatient(item), askedAt(item)]).toEqual([false, new Date(60_000)])
    expect(isPatient(of({ ...live, is_live: false })[0])).toBe(true)
    expect(of({ ...live, waiting: ["coder"] })).toHaveLength(1)
  })

  it("has a team that a restart cut off as one item, before what may wait", () => {
    const row = {
      id: "g",
      runtime_id: "g",
      called: { bob: "Bobby" },
      questions: [{ id: "q", creature: "eve", wait: false, text: "Blue?" }],
      cut_off: [{ id: "cut_off:b1", creatures: ["ann", "bob", "cid", "dan"], at: 5 }],
    }
    const [cut, patient] = waitingItems({ targets: [], rows: [row] })
    expect(patient.who).toBe("eve")
    expect(isPatient(cut)).toBe(false)
    expect(creaturesOf(cut)).toEqual(["ann", "bob", "cid", "dan"])
    expect(shownWho(cut)).toBe("ann, Bobby, cid +1")
    // An older list does not bring back what was just told to go on.
    const settledAt = (key) => (key === cut.key ? 9 : 0)
    const at = (_receivedAt) =>
      waitingItems({ targets: [], rows: [{ ...row, _receivedAt }], settledAt }).length
    expect([at(8), at(10)]).toEqual([1, 2])
  })

  it("counts only questions that can still be answered", () => {
    expect(isOpenPrompt(ask("e", []))).toBe(true)
    for (const end of ["replied", "superseded", "timedOut"]) {
      expect(isOpenPrompt({ ...ask("e", []), [end]: true })).toBe(false)
    }
  })
})

describe("the shared list", () => {
  beforeEach(() => {
    vi.useFakeTimers()
    setActivePinia(createPinia())
    clearAttentionRegistry()
    _resetWaitingForTests()
  })

  it("shows every question in the pill, and in a row how many more there are", () => {
    const asks = [{ creature: "coder", id: "e", tool: "bash", subagent: "", text: "ls", count: 3 }]
    useConversationsStore().rows = [
      { runtime_id: "g9", is_live: true, waiting: ["coder", "solo"], asks, _receivedAt: 5 },
    ]
    expect(mount(WaitingPill).text()).toContain("4")
    const more = useWaiting().items.value.map((item) =>
      mount(WaitingRow, { props: { item } }).find("[data-test='waiting-more']"),
    )
    expect(more.map((m) => m.exists() && m.text())).toEqual(["+2", false])
    // A tab says so too, also of a session that this page has not opened yet.
    const mark = (target) =>
      mount(TabItem, { props: { tab: { id: target, kind: "attach", target } } })
        .find("[data-test='tab-asks']")
        .exists()
    expect([mark("g9"), mark("g1")]).toEqual([true, false])
  })
  afterEach(() => {
    _resetWaitingForTests()
    vi.useRealTimers()
  })

  function follow() {
    const chat = useChatStore("s1")
    chat._instanceGraphId = "g1"
    chat.messagesByTab = { coder: [ask("e1", [arg("ls")])] }
    const event = { type: "confirm", event_id: "e1", interactive: true }
    publishAttention("s1", "coder", reduceAttention(createAttentionState(), event), event)
    return chat
  }

  it("answers in the conversation that asked, and an old list does not bring it back", async () => {
    const chat = follow()
    const conversations = useConversationsStore()
    conversations.rows = [
      { id: "c", runtime_id: "g1", is_live: true, waiting: ["coder"], _receivedAt: Date.now() },
    ]
    const waiting = useWaiting()
    expect(waiting.items.value.map((i) => i.key)).toEqual(["e1"])
    const reply = vi.spyOn(chat, "submitUIReply").mockReturnValue(true)
    expect(waiting.answer(waiting.items.value[0], "allow_once")).toBe(true)
    expect(reply).toHaveBeenCalledWith("coder", "e1", "allow_once", {})
    chat.messagesByTab.coder[0].replied = true
    const state = createAttentionState()
    publishAttention("s1", "coder", state, { type: "ui_reply_ack", event_id: "e1" })
    await flushPromises()
    expect(waiting.items.value).toEqual([])
    await vi.advanceTimersByTimeAsync(2000)
    expect(api.listOpen).toHaveBeenCalled()
  })

  it("leaves out of the sidebar what holds up the session on the screen, not what may wait", async () => {
    const asks = [{ creature: "scout", id: "q", text: "Which?", wait: false, asked_at: 60 }]
    useConversationsStore().rows = [
      { runtime_id: "g1", is_live: true, waiting: ["coder"], questions: asks, _receivedAt: 5 },
      { runtime_id: "g2", is_live: true, waiting: ["solo"], _receivedAt: 5 },
    ]
    const tabs = useTabsStore()
    const focused = vi.spyOn(document, "hasFocus").mockReturnValue(true)
    window.dispatchEvent(new Event("focus"))
    const beside = () => useWaiting().elsewhere.value.map((item) => item.who)
    expect(beside()).toEqual(expect.arrayContaining(["coder", "scout", "solo"]))
    tabs.openTab({ kind: "attach", id: "attach:g1", target: "g1" })
    expect(beside().sort()).toEqual(["scout", "solo"])
    expect(useWaiting().count.value).toBe(2)
    focused.mockReturnValue(false)
    window.dispatchEvent(new Event("blur"))
    expect(useWaiting().count.value).toBe(3)
    focused.mockReturnValue(true)
    window.dispatchEvent(new Event("focus"))
    tabs.openTab({ kind: "inspector", id: "inspect:g1", target: "g1" })
    expect(beside()).toContain("coder")
  })

  it("counts what the server still lists of a session that this window no longer follows", async () => {
    follow()
    const asks = [{ creature: "coder", id: "e1", tool: "bash", text: "ls" }]
    useConversationsStore().rows = [
      { runtime_id: "g1", is_live: true, waiting: ["coder"], asks, _receivedAt: Date.now() },
    ]
    expect(useWaiting().items.value.map((item) => item.message?.eventId)).toEqual(["e1"])
    // Its chat was closed; nobody answered.
    clearAttentionRegistry()
    await flushPromises()
    expect(useWaiting().items.value.map((item) => item.asked?.text)).toEqual(["ls"])
  })

  it("does not call a question over by a list from before its notification", () => {
    const told = Date.now()
    Object.assign(useConversationsStore(), { rows: [], asked: true, readAt: told - 20_000 })
    const { isOver } = useWaiting()
    expect(isOver("e1", "g1", told)).toBe(false)
    useConversationsStore().readAt = told + 5_000
    expect(isOver("e1", "g1", told)).toBe(true)
  })

  it("leaves out what a page beside the tabs shows, as long as it shows it", async () => {
    useConversationsStore().rows = [
      { runtime_id: "g1", is_live: true, waiting: ["keeper"], _receivedAt: 5 },
    ]
    vi.spyOn(document, "hasFocus").mockReturnValue(true)
    window.dispatchEvent(new Event("focus"))
    const seen = ref(true)
    setAppMode("studio")
    const page = mount({ setup: () => useShowsSession("g1", seen), template: "<i />" })
    expect(useWaiting().count.value).toBe(0)
    seen.value = false
    await flushPromises()
    expect(useWaiting().count.value).toBe(1)
    seen.value = true
    await flushPromises()
    page.unmount()
    expect(useWaiting().count.value).toBe(1)
    setAppMode("terrarium")
  })

  it("counts a drive that stopped until it is decided about, and leads to the list for it", async () => {
    const drive = { creature: "solo", drive_id: "d1", title: "Watch", at: "2026-12-24T10:00:00Z" }
    const row = { runtime_id: "g1", is_live: true, waiting: [], asks: [], questions: [] }
    useConversationsStore().rows = [{ ...row, stopped_drives: [drive], _receivedAt: Date.now() }]
    const waiting = useWaiting()
    expect([waiting.count.value, waiting.held.value]).toEqual([1, false])
    waiting.openQuestion(`drive:d1@${drive.at}`, "g1")
    await flushPromises()
    expect(useTabsStore().activeTab.kind).toBe("waiting")
    waiting.decided("d1")
    expect(waiting.count.value).toBe(0)
  })

  it("says so when the answer could not be sent", () => {
    const chat = follow()
    vi.spyOn(chat, "submitUIReply").mockReturnValue(false)
    const waiting = useWaiting()
    expect(waiting.answer(waiting.items.value[0], "deny")).toBe(false)
    expect(ElMessage.error).toHaveBeenCalled()
  })
})
