/** The conversation beside the active one: choosing, swapping, reading, sending and restoring it. */

import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat.js"

const INSTANCE = {
  id: "g1",
  graph_id: "g1",
  type: "terrarium",
  creatures: [{ name: "alice" }, { name: "bob" }],
  channels: [{ name: "team" }],
}

class FakeSocket {
  static OPEN = 1
  readyState = 1
  sent = []
  send(text) {
    this.sent.push(JSON.parse(text))
  }
  close() {}
}

function open(instance = INSTANCE) {
  setActivePinia(createPinia())
  const chat = useChatStore()
  chat.initForInstance(instance)
  return chat
}

beforeEach(() => {
  localStorage.clear()
  vi.stubGlobal("WebSocket", FakeSocket)
})

describe("the second conversation", () => {
  it("is chosen, changes places with the active one, and is remembered with the session", () => {
    let chat = open()
    chat.openTab("alice")
    chat.openSecondTab("alice")
    expect(chat.secondTab).toBeNull()
    chat.openSecondTab("bob")
    expect([chat.activeTab, chat.secondTab]).toEqual(["alice", "bob"])

    chat.openTab("bob")
    expect([chat.activeTab, chat.secondTab]).toEqual(["bob", "alice"])
    chat.setActiveTab("alice")
    expect([chat.activeTab, chat.secondTab]).toEqual(["alice", "bob"])
    chat.openTab("ch:team")
    expect([chat.activeTab, chat.secondTab]).toEqual(["ch:team", "bob"])

    chat = open()
    expect([chat.activeTab, chat.secondTab]).toEqual(["ch:team", "bob"])
    chat.closeSecondTab()
    chat = open()
    expect([chat.activeTab, chat.secondTab]).toEqual(["ch:team", null])
  })

  it("is not opened again for one who left the session since", () => {
    let chat = open()
    chat.openTab("bob")
    chat.openSecondTab("ch:team")
    chat = open({ ...INSTANCE, creatures: [{ name: "alice" }], channels: [{ name: "plans" }] })
    expect([chat.tabs, chat.activeTab, chat.secondTab]).toEqual([["alice"], "alice", null])
  })

  it("does not follow into another session, and goes when its own conversation closes", () => {
    const chat = open()
    chat.openTab("alice")
    chat.openSecondTab("bob")
    chat.closeTab("alice")
    expect([chat.activeTab, chat.secondTab]).toEqual(["bob", null])
    chat.openSecondTab("alice")
    chat.closeTab("alice")
    expect(chat.secondTab).toBeNull()

    chat.openSecondTab("alice")
    chat.initForInstance({ ...INSTANCE, id: "g2", graph_id: "g2" })
    expect(chat.secondTab).toBeNull()
  })

  it("follows a rename", () => {
    const chat = open()
    chat.openTab("alice")
    chat.openSecondTab("bob")
    chat.retarget("bob", "robert")
    expect(chat.secondTab).toBe("robert")
  })

  it("counts as read only while it is on screen", () => {
    const chat = open()
    chat.openTab("alice")
    chat.openSecondTab("ch:team")
    const say = (text) =>
      chat._onMessage({ type: "channel_message", channel: "team", sender: "bob", content: text })
    say("one")
    expect(chat.unreadCounts["ch:team"]).toBe(1)
    chat.setSecondTabShown(true)
    expect(chat.unreadCounts["ch:team"]).toBeUndefined()
    say("two")
    expect(chat.unreadCounts["ch:team"]).toBeUndefined()
    chat.setSecondTabShown(false)
    say("three")
    expect(chat.unreadCounts["ch:team"]).toBe(1)
  })

  it("gets the message sent from its own composer, not the active conversation", async () => {
    const chat = open()
    chat.openTab("alice")
    chat.openSecondTab("bob")
    chat._ws = new FakeSocket()
    await chat.send("for bob", { tab: "bob" })
    expect(chat._ws.sent.map((m) => [m.target, m.content[0].text])).toEqual([["bob", "for bob"]])
    expect(chat.messagesByTab.bob.at(-1).content).toBe("for bob")
    expect(chat.messagesByTab.alice).toEqual([])
    expect([chat.processingByTab.bob, chat.processing]).toEqual([true, false])
    expect([chat.viewsRunningBranch("bob"), chat.viewingRunningBranch]).toEqual([true, false])
  })
})
