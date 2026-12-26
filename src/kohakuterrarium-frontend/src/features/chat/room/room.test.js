import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

import { useNotificationsStore } from "@/state/attention/notifications"
import { roomsAPI } from "@/state/rooms/roomsApi"
import { mountInRoom, row } from "@/features/session/testing/roomHost"
import { terrariumAPI } from "@/platform/api/api"
import { useTabsStore } from "@/state/tabs/tabs"

beforeEach(() => {
  vi.restoreAllMocks()
  setActivePinia(createPinia())
  localStorage.clear()
})
const toasts = () => useNotificationsStore().toasts

describe("members", () => {
  // The server's answer shows in the roster the next refresh brings.
  function wired(instance) {
    const put = (list, on) => (session, id, channel, way) => {
      const target = instance.value.creatures.find((c) => c.creature_id === id)
      target[`${way}_channels`] = on ? [channel] : []
      list.push([id, channel, way])
      return Promise.resolve({})
    }
    const calls = { on: [], off: [] }
    vi.spyOn(terrariumAPI, "wireCreature").mockImplementation(put(calls.on, true))
    vi.spyOn(terrariumAPI, "unwireCreature").mockImplementation(put(calls.off, false))
    return calls
  }

  it("lists who is in the channel and who can join, and puts one in both ways", async () => {
    const { room, instance } = mountInRoom()
    const calls = wired(instance)
    expect(room.members.value.map((m) => m.name)).toEqual(["ann", "bob"])
    expect(room.others.value.map((m) => m.name)).toEqual(["cy"])
    expect(room.about.value).toBe("Work items")
    await room.join("cy")
    expect(calls.on).toEqual([
      ["cy_1", "tasks", "listen"],
      ["cy_1", "tasks", "send"],
    ])
    expect(room.others.value).toEqual([])
  })

  it("changes only the way that differs", async () => {
    const { room, instance } = mountInRoom()
    const calls = wired(instance)
    await room.setMode("ann", "listen")
    expect(calls).toEqual({ on: [], off: [["ann_1", "tasks", "send"]] })
  })

  it.each([
    ["listen", "send"],
    ["send", "listen"],
  ])("goes from %s to %s through both, and shows both when the end fails", async (from, to) => {
    const creatures = [
      {
        name: "ann",
        creature_id: "ann_1",
        [`${from}_channels`]: ["tasks"],
        [`${to}_channels`]: [],
      },
    ]
    const { room, instance, ctx } = mountInRoom(null, { creatures })
    const calls = wired(instance)
    const refresh = vi.spyOn(ctx, "refresh")
    terrariumAPI.unwireCreature.mockRejectedValue(new Error("offline"))
    expect(await room.setMode("ann", to)).toBe(false)
    expect(calls.on).toEqual([["ann_1", "tasks", to]])
    expect(terrariumAPI.unwireCreature).toHaveBeenCalledWith("g1", "ann_1", "tasks", from)
    expect(refresh).toHaveBeenCalledOnce()
    expect(room.members.value).toMatchObject([{ name: "ann", listens: true, sends: true }])
    expect(toasts()).toMatchObject([{ level: "error", body: "offline" }])
    expect(room.working.value.size).toBe(0)
  })

  it("takes one out and Undo brings it back as it was", async () => {
    const { room, instance } = mountInRoom()
    const calls = wired(instance)
    await room.leave("bob")
    expect(calls.off).toEqual([["bob_1", "tasks", "listen"]])
    expect(room.members.value.map((m) => m.name)).toEqual(["ann"])
    await toasts()[0].actions[0].run()
    expect(calls.on).toEqual([["bob_1", "tasks", "listen"]])
  })

  it.each([
    ["it is a member again by another way", ({ room }) => room.join("bob")],
    [
      "another window put it back",
      ({ instance }) => (instance.value.creatures[1].send_channels = ["tasks"]),
    ],
    [
      "another session is opened",
      () => useTabsStore().openTab({ kind: "attach", id: "attach:g2", target: "g2" }),
    ],
  ])("offers Undo until %s", async (_, act) => {
    const host = mountInRoom()
    wired(host.instance)
    const tabs = useTabsStore()
    tabs.openTab({ kind: "attach", id: "attach:g1", target: "g1" })
    await host.room.leave("bob")
    tabs.openTab({ kind: "settings", id: "settings" })
    await flushPromises()
    expect(toasts()).toHaveLength(1)
    await act(host)
    await flushPromises()
    expect(toasts()).toEqual([])
  })

  it("says why a member could not be changed and offers no undo", async () => {
    const { room } = mountInRoom()
    vi.spyOn(terrariumAPI, "unwireCreature").mockRejectedValue(new Error("offline"))
    await room.leave("bob")
    expect(toasts()).toHaveLength(1)
    expect(toasts()[0]).toMatchObject({ level: "error", body: "offline" })
    expect(room.working.value.size).toBe(0)
  })
})

describe("messages", () => {
  const rows = () => [row("m1", "human", "Who?"), row("m2", "ann", "I", { replyTo: "m1" })]

  it("goes to a quoted message, back to the one that led there, and no further", async () => {
    const { room, viewport, chat } = mountInRoom(null, { rows: rows() })
    const from = chat.messagesByTab["ch:tasks"][1]
    await room.jumpTo("m1", from)
    expect(room.flash.value).toBe("m1")
    expect(room.pill.value).toEqual({ kind: "back", from: "ch_m2" })
    room.goBack()
    await flushPromises()
    expect(viewport.shown).toEqual(["ch_m1", "ch_m2"])
    expect(room.pill.value).toBe(null)
  })

  it("looks for one in older pages, and says when it is gone", async () => {
    const { room, viewport, chat } = mountInRoom(null, { rows: rows() })
    let found
    viewport.readBackTo = (find) => new Promise((done) => (found = () => done(find())))
    const trip = room.jumpTo("m0")
    expect(room.pill.value).toEqual({ kind: "finding" })
    chat.messagesByTab["ch:tasks"].unshift(row("m0", "ann", "old"))
    found()
    await trip
    expect(viewport.shown).toEqual(["ch_m0"])
    const lost = room.jumpTo("never")
    found()
    await lost
    expect(room.pill.value).toBe(null)
    expect(toasts()).toHaveLength(1)
  })

  it("opens a message from another conversation, and says when it is gone", async () => {
    const { room, viewport, chat } = mountInRoom(null, {
      rows: rows(),
      chat: { landing: null, historyPageByTab: { "ch:tasks": { initialized: true } } },
    })
    chat.activeTab = "ann"
    await flushPromises()
    room.openMessage("tasks", "m1")
    await flushPromises()
    expect([chat.activeTab, viewport.shown, room.flash.value]).toEqual([
      "ch:tasks",
      ["ch_m1"],
      "m1",
    ])
    expect(toasts()).toEqual([])
    room.openMessage("tasks", "never")
    await flushPromises()
    expect(viewport.shown).toEqual(["ch_m1"])
    expect(toasts()).toHaveLength(1)
  })

  const cut = (id) => ({ id, role: "file_note", note: { kind: "cut_off" } })
  const asked = (id) => ({ id, role: "trigger", content: "news" })
  it.each([
    ["its line at the end", [asked("q1"), cut("n1")], ["end"], "n1"],
    ["its line above another note", [asked("q1"), cut("n1"), { id: "x" }], ["n1"], "n1"],
    [
      "the end, not the line of an earlier turn",
      [cut("n1"), asked("q2"), { id: "e2" }],
      ["end"],
      "e2",
    ],
  ])("goes to where the last turn broke off: %s", async (_name, rows, shown, lit) => {
    const { room, viewport } = mountInRoom(null, {
      chat: { activeTab: "ann", messagesByTab: { ann: rows } },
    })
    viewport.followAfterSend = () => viewport.shown.push("end")
    await room.showBreak()
    expect([viewport.shown, room.flash.value]).toEqual([shown, lit])
  })

  it("goes to what an answer to a creature quotes and back, and says when it is gone", async () => {
    const said = (id, role, turnIndex, content) => ({ id, role, turnIndex, content })
    const rows = [
      said("q1", "user", 1, "Where is the kettle?"),
      said("a1", "assistant", 1, "On the stove."),
      said("q2", "user", 2, "Thank you"),
    ]
    const { room, viewport } = mountInRoom(null, {
      chat: { activeTab: "ann", messagesByTab: { ann: rows } },
    })
    await room.goToAnswered({ by: "creature", turn: 1, text: "On the stove." }, rows[2])
    expect(room.flash.value).toBe("a1")
    room.goBack()
    expect(viewport.shown).toEqual(["a1", "q2"])
    // The server has written the question down meanwhile.
    await room.goToAnswered({ by: "creature", turn: 1, text: "On the stove." }, rows[2])
    rows[2].id = "q2-kept"
    room.goBack()
    expect(viewport.shown).toEqual(["a1", "q2", "a1", "q2-kept"])
    expect(toasts()).toEqual([])
    rows[1].assistantBranchCount = 2
    await room.goToAnswered({ by: "creature", turn: 1, text: "On the shelf." }, rows[2])
    expect(room.flash.value).toBe("a1")
    expect(toasts()).toHaveLength(1)
    useNotificationsStore().toasts.length = 0
    await room.goToAnswered({ by: "creature", turn: 7, text: "Elsewhere" })
    expect(toasts()).toMatchObject([{ title: "That message is no longer in this chat" }])
  })

  it("forgets a search when the reader opens something else", async () => {
    const { room, viewport, chat } = mountInRoom(null, { rows: rows() })
    let found
    viewport.readBackTo = (find) => new Promise((done) => (found = () => done(find())))
    const trip = room.jumpTo("m0")
    chat.activeTab = "ann"
    found()
    await trip
    expect([viewport.shown, room.pill.value, toasts()]).toEqual([[], null, []])
  })

  it("keeps the message being answered per channel", () => {
    const { room, chat } = mountInRoom(null, { rows: rows() })
    room.replyTo(rows()[1])
    chat.activeTab = "ch:other"
    expect(room.replying.value).toBe(null)
    chat.activeTab = "ch:tasks"
    expect(room.replying.value.message_id).toBe("m2")
    room.dropReply()
    expect(room.replying.value).toBe(null)
  })

  it("sends what an inline UI says as an answer to its message", async () => {
    const { room, chat } = mountInRoom(null, { rows: rows() })
    await room.say("North", rows()[1])
    expect(chat.sent).toEqual([["North", { tab: "ch:tasks", replyTo: "m2", beside: true }]])
    chat.send = () => Promise.reject(new Error("offline"))
    await room.say("North", rows()[1])
    expect(toasts()[0]).toMatchObject({ level: "error", title: "Not sent: offline" })
  })

  it("marks the first unread message once", async () => {
    const { room, chat } = mountInRoom(null, {
      rows: rows(),
      chat: { firstUnreadByTab: { "ch:tasks": "m2" } },
    })
    expect(room.firstUnread.value).toBe("m2")
    chat.activeTab = "ann"
    await flushPromises()
    chat.activeTab = "ch:tasks"
    await flushPromises()
    expect(room.firstUnread.value).toBe("")
  })
})

describe("what the server knows of the channel", () => {
  const news = { last: null, new: 1, first_new: "m2", decisions: 1, decided_last: "m2" }

  it("is read once its end is seen, and tells what was decided", async () => {
    const read = vi.spyOn(roomsAPI, "read").mockResolvedValue({})
    vi.spyOn(roomsAPI, "list").mockResolvedValue({ g1: { tasks: news } })
    vi.spyOn(roomsAPI, "decisions").mockResolvedValue([{ message_id: "m2" }])
    const all = [row("m1", "human", "Who?"), row("m2", "ann", "I")]
    const { room, viewport, chat } = mountInRoom(null, {
      rows: all,
      chat: { landing: null, historyPageByTab: {} },
    })
    viewport.isNearBottom = ref(false)
    chat.historyPageByTab = { "ch:tasks": { initialized: true } }
    await flushPromises()
    expect(room.firstUnread.value).toBe("m2")
    expect(all.map(room.isDecided)).toEqual([false, true])
    expect(read).not.toHaveBeenCalled()
    viewport.isNearBottom.value = true
    await flushPromises()
    expect(read.mock.calls).toEqual([["g1", "tasks", "m2"]])
  })
})

describe("under the last message", () => {
  it("stands who is at work, members only", () => {
    const { room, chat } = mountInRoom()
    expect(room.workingLine.value).toBe("")
    chat.processingByTab = { ann: true, bob: true, cy: true }
    expect(room.workingLine.value).toBe("Working: ann, bob")
    expect(room.teamWorks.value).toBe(true)
    chat.processingByTab = { cy: true }
    expect(room.teamWorks.value).toBe(false)
  })

  it("stands who was asked there and answered elsewhere, not who only read along", () => {
    const { room } = mountInRoom()
    const both = { answeredBy: ["ann", "bob"] }
    const called = row("m1", "human", "@ann which one?", both)
    const toAll = row("m2", "human", "hello", both)
    const between = row("m3", "cy", "done", both)
    expect([called, toAll, between].map((one) => room.answeredApart(one))).toEqual([
      ["ann"],
      ["ann", "bob"],
      [],
    ])
  })

  it("stands that nobody hears the user, until someone listens", () => {
    const deaf = [
      { name: "ann", creature_id: "ann_1", listen_channels: [], send_channels: ["tasks"] },
    ]
    const { room, instance } = mountInRoom(null, {
      rows: [row("m1", "human", "Who?")],
      creatures: deaf,
    })
    expect(room.unheard.value).toBe("m1")
    instance.value.creatures[0].listen_channels = ["tasks"]
    expect(room.unheard.value).toBe("")
  })
})
