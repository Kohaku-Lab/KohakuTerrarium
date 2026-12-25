import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat.js"
import { syncRoster } from "./roster.js"

const creature = (name, id) => ({ name, creature_id: id })
const session = (creatures, channels = []) => ({ id: "g1", graph_id: "g1", creatures, channels })

let chat
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  chat = useChatStore()
  chat.ensureVisibleHistory = vi.fn()
  chat._instanceId = "g1"
  chat.creatureIdsByTab = { alice: "c1", bob: "c2" }
  chat.tabs = ["alice", "bob", "ch:work", "ch:notes"]
  chat.activeTab = "alice"
  for (const tab of chat.tabs)
    chat.messagesByTab[tab] = [{ id: tab, role: "user", content: `of ${tab}` }]
  localStorage.setItem("kt.chat.draft.g1.alice", "a draft")
})
const wrote = () =>
  chat.messagesByTab["ch:notes"].map((row) => [row.sender, row.quote?.sender, ...row.answeredBy])
const said = (tab) => chat.messagesByTab[tab]?.map((one) => one.content)

describe("a name given in another window", () => {
  it("keeps the conversation, its draft and its place for a creature and a channel", () => {
    const channels = [{ name: "plans", former_names: ["old", "work"] }, { name: "notes" }]
    syncRoster(chat, session([creature("anna", "c1"), creature("bob", "c2")], channels))
    expect(chat.tabs).toEqual(["anna", "bob", "ch:plans", "ch:notes"])
    expect(chat.activeTab).toBe("anna")
    expect(said("anna")).toEqual(["of alice"])
    expect(said("ch:plans")).toEqual(["of ch:work"])
    expect(localStorage.getItem("kt.chat.draft.g1.anna")).toBe("a draft")
  })

  it("calls those who wrote in a channel, are quoted or answered by it", () => {
    const row = (sender, senderId, more) => ({ role: "channel", sender, senderId, ...more })
    syncRoster(chat, session([creature("alice", "c1"), creature("bob", "c2")]))
    chat.messagesByTab["ch:notes"] = [
      row("alice", "c1", { quote: { sender: "bob", sender_id: "c2" }, answeredBy: ["bob"] }),
      row("bob", "c0", { answeredBy: [] }),
      row("human", "", { answeredBy: [] }),
    ]
    syncRoster(
      chat,
      session([creature("anna", "c1"), { ...creature("ben", "c2"), former_ids: ["c0"] }]),
    )
    const now = [
      ["anna", "ben", "ben"],
      ["ben", undefined],
      ["human", undefined],
    ]
    expect(wrote()).toEqual(now)
    // One who left keeps the last name, also when the messages are read again.
    syncRoster(chat, session([creature("ben", "c2")]))
    chat.messagesByTab["ch:notes"][0].sender = "alice"
    chat._rebuildMessageIndexes("ch:notes")
    expect(wrote()).toEqual(now)
  })

  it("leaves a conversation alone whose name somebody else has now", () => {
    const channels = [{ name: "plans", former_names: ["work"] }, { name: "work" }]
    syncRoster(chat, session([creature("alice", "c3"), creature("bob", "c2")], channels))
    expect(chat.tabs).toContain("ch:work")
    expect(said("ch:work")).toEqual(["of ch:work"])
    // Another creature of that name begins without what was said to the one before.
    expect(said("alice")).toEqual([])
  })
})
