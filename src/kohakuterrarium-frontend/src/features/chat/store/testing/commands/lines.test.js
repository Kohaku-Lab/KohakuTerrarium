/** Where a line of the composer goes: a command, a skill, a message, a channel. */

import { beforeEach, describe, expect, it, vi } from "vitest"

import { terrariumAPI } from "@/platform/api/api"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useNotificationsStore } from "@/state/attention/notifications"
import { listen, openChat, roles, useFreshChat, words } from "../openChat"

useFreshChat()

const TAB = { key: "main", creature: "main", type: "creature" }
const INVENTORY = {
  commands: [{ name: "model", aliases: ["LLM"] }],
  skills: [
    { name: "tidy", enabled: true },
    { name: "CodeReview", enabled: true },
    { name: "old", enabled: false },
  ],
}
const text = (content) => [{ type: "text", text: content }]

let chat
let sent
let run
beforeEach(() => {
  chat = openChat()
  sent = listen(chat)
  run = vi.spyOn(terrariumAPI, "executeCreatureCommand").mockResolvedValue({ output: "ok" })
})

/** Type a line the way the composer does. */
async function type(line) {
  // A command empties the kept inventory.
  chat.commandInventoryByTab.main = INVENTORY
  chat._commandInventoryFetchedAtByTab.main = Date.now()
  chat.markSlashTarget("main", await chat.prepareSlashSend(TAB, line))
  return await chat.send(text(line))
}

describe("a line with a slash", () => {
  it.each([
    ["/model", ["model", "", "/model"]],
    ["/llm openai/x", ["llm", "openai/x", "/llm openai/x"]],
    ["/Model a b", ["model", "a b", "/model a b"]],
  ])("%s runs as a command and is no message", async (line, call) => {
    expect(await type(line)).toEqual({ handled: "command", result: { output: "ok" } })
    expect(run).toHaveBeenCalledExactlyOnceWith("g1", "main", ...call)
    expect(sent).toEqual([])
    expect(chat.messagesByTab.main).toEqual([])
    expect(chat.processingByTab.main).toBeFalsy()
    // What a command may change is asked for again.
    expect(chat._commandInventoryFetchedAtByTab.main).toBeUndefined()
  })

  it.each(["/tidy now", "/codereview focus", "/old", "/tmp/a.txt is empty"])(
    "%s is a message",
    async (line) => {
      expect(await type(line)).toBeUndefined()
      expect(run).not.toHaveBeenCalled()
      expect(sent).toMatchObject([{ type: "input", target: "main", content: text(line) }])
      expect(words(chat.messagesByTab.main)).toEqual([line])
    },
  )

  it("finds a skill however it is written, and needs no list for one that was chosen", async () => {
    chat.commandInventoryByTab.main = INVENTORY
    chat._commandInventoryFetchedAtByTab.main = Date.now()
    const skill = { type: "skill", name: "CodeReview" }
    expect(await chat.prepareSlashSend(TAB, "/codereview focus")).toEqual(skill)
    expect(await chat.prepareSlashSend(TAB, "/old")).toBeNull()
    chat.markSlashTarget("main", skill)
    vi.spyOn(chat, "loadCommandInventory").mockRejectedValue(new Error("no inventory"))
    expect(await chat.prepareSlashSend(TAB, "/CodeReview focus")).toEqual(skill)
  })

  it("goes as text, with the page's language, where the host has no route for it", async () => {
    useLocaleStore().$patch({ locale: "ja" })
    terrariumAPI.hasCommandRoute = () => false
    try {
      await chat.send(text("/status"))
      await chat.send(text("hello"))
    } finally {
      delete terrariumAPI.hasCommandRoute
    }
    expect(sent[0]).toMatchObject({ type: "input", language: "ja" })
    expect(sent[1]).not.toHaveProperty("language")
    expect(sent[1].by).toBe("page")
  })
})

describe("the list of commands", () => {
  const asked = []
  beforeEach(() => {
    asked.length = 0
    vi.spyOn(terrariumAPI, "getCreatureCommandInventory").mockImplementation(
      () => new Promise((resolve) => asked.push(resolve)),
    )
  })
  const list = (name) => ({ commands: [{ name }], skills: [] })

  it("is the newest one, though an older request is answered last", async () => {
    const first = chat.loadCommandInventory(TAB, { force: true })
    const second = chat.loadCommandInventory(TAB, { force: true })
    asked[1](list("new"))
    await expect(second).resolves.toEqual(list("new"))
    asked[0](list("old"))
    await expect(first).resolves.toEqual(list("new"))
    expect(chat.commandInventoryByTab.main).toEqual(list("new"))
  })

  it("is asked for again when it changed while the answer was under way", async () => {
    const pending = chat.loadCommandInventory(TAB)
    chat.invalidateCommandInventory(TAB)
    asked[0](list("stale"))
    await vi.waitFor(() => expect(asked).toHaveLength(2))
    asked[1](list("fresh"))
    await expect(pending).resolves.toEqual(list("fresh"))
    expect(chat.commandInventoryByTab.main).toEqual(list("fresh"))
  })
})

describe("a line that the server took as a command", () => {
  const answer = (activity_type, command, detail) =>
    chat._onMessage({ type: "activity", source: "main", activity_type, command, detail })

  it("becomes its answer, and gives the composer back", async () => {
    await chat.send(text("/old"))
    answer("command_error", "/old", "Skill 'old' is disabled.")
    expect(chat.messagesByTab.main).toMatchObject([
      { role: "command_result", command: "/old", error: "Skill 'old' is disabled." },
    ])

    // While a turn runs the line waits above the composer; it leaves that place too.
    await chat.send(text("/later"))
    expect(chat.queuedMessagesByTab.main).toHaveLength(1)
    answer("command_result", "/later", "done")
    expect(chat.queuedMessagesByTab.main).toHaveLength(0)
    expect(chat.messagesByTab.main[1]).toMatchObject({ command: "/later", content: "done" })
    chat._onMessage({ type: "idle", source: "main" })
    expect(chat.processingByTab.main).toBe(false)
  })

  it("does not cut a running reply in two", () => {
    const say = (content) => chat._onMessage({ type: "text", source: "main", content })
    say("check each rec")
    chat.addCommandResult("main", "/jobs", { output: "No running jobs" })
    say("ord")
    expect(words(chat.messagesByTab.main)).toEqual(["check each record", "No running jobs"])
    expect(roles(chat.messagesByTab.main)).toEqual(["assistant", "command_result"])
    chat._onMessage({ type: "processing_end", source: "main" })
    expect(chat.messagesByTab.main[0]._streaming).toBe(false)
  })
})

it("refuses a message while there is no line, and shows none", async () => {
  sent = listen(chat, WebSocket.CLOSED)
  await expect(chat.send(text("hello"))).rejects.toThrow(/not connected/i)
  expect(sent).toEqual([])
  expect(chat.messagesByTab.main).toEqual([])
})

describe("a line for a channel", () => {
  it("goes there without the creature's line, whatever it begins with, and names who gets it later", async () => {
    chat.activeTab = "ch:team"
    chat.messagesByTab["ch:team"] = []
    sent = listen(chat, WebSocket.CLOSED)
    const post = vi
      .spyOn(terrariumAPI, "sendToChannel")
      .mockResolvedValueOnce({ message_id: "m1", held_for: ["desk", "lab"] })
      .mockResolvedValueOnce({ message_id: "m2", not_delivered_to: ["desk"] })
      .mockResolvedValue({ message_id: "m3" })
    const notes = () => useNotificationsStore().toasts.map((note) => note.title)

    await chat.send(text("hello team"))
    expect(notes()).toEqual([expect.stringContaining("Not on desk, lab yet")])
    await chat.send("again")
    expect(notes()).toHaveLength(2)
    expect(notes().some((title) => title.includes("Not delivered to desk"))).toBe(true)
    await chat.send("/goal set X")
    expect(notes()).toHaveLength(2)

    const id = expect.any(String)
    const posted = (line) => ["g1", "team", text(line), "human", null, id]
    expect(post.mock.calls).toEqual(["hello team", "again", "/goal set X"].map(posted))
    expect(run).not.toHaveBeenCalled()
    expect(sent).toEqual([])
    // The channel's own message is the only row.
    expect(chat.messagesByTab["ch:team"]).toEqual([])
    const said = { channel: "team", sender: "human", content: "hello team", message_id: "m1" }
    chat._handleChannelMessage(said)
    expect(chat.messagesByTab["ch:team"]).toMatchObject([
      { role: "channel", sender: "human", content: "hello team" },
    ])
  })

  it("can answer one message of it", async () => {
    chat.messagesByTab["ch:team"] = []
    const post = vi.spyOn(terrariumAPI, "sendToChannel").mockResolvedValue({ message_id: "m9" })
    await chat.send("me", { tab: "ch:team", replyTo: "m1" })
    expect(post.mock.lastCall).toEqual([
      "g1",
      "team",
      text("me"),
      "human",
      "m1",
      expect.any(String),
    ])
  })
})
