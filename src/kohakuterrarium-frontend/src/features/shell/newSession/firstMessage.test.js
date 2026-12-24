import { flushPromises } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { effectScope, reactive, ref } from "vue"

import { leaveFirstMessage, useFirstMessage } from "./firstMessage"

let scope
let id = 0
beforeEach(() => {
  id += 1
  scope = effectScope()
})
afterEach(() => scope.stop())

function open(overrides = {}) {
  const chat = reactive({
    _instanceId: `s${id}`,
    _instanceGraphId: null,
    _historyLoaded: false,
    wsStatus: "reconnecting",
    ...overrides,
  })
  const focus = vi.fn()
  const select = vi.fn()
  const composer = {
    inputText: ref(""),
    attachments: ref([]),
    send: vi.fn(async () => {}),
    composerEl: ref({ focus, textarea: { select } }),
    focus,
    select,
  }
  scope.run(() => useFirstMessage({ chat, tabKey: ref("root"), composer }))
  return { chat, composer }
}
const connect = async (chat) => {
  Object.assign(chat, { _historyLoaded: true, wsStatus: "open" })
  await flushPromises()
}

describe("the message a session starts with", () => {
  it("waits for the connection and is sent once, through the composer", async () => {
    const file = { name: "a.txt" }
    leaveFirstMessage(`s${id}`, { text: "do it", attachments: [file] })
    const { chat, composer } = open()
    await flushPromises()
    expect(composer.send).not.toHaveBeenCalled()
    await connect(chat)
    expect(composer.inputText.value).toBe("do it")
    expect(composer.attachments.value).toEqual([file])
    expect(composer.send).toHaveBeenCalledTimes(1)
    chat.wsStatus = "reconnecting"
    await flushPromises()
    await connect(chat)
    expect(composer.send).toHaveBeenCalledTimes(1)
  })

  it("arrives after its chat is open, also under the graph's id", async () => {
    const { chat, composer } = open({ _instanceId: "att", _instanceGraphId: `s${id}` })
    await connect(chat)
    leaveFirstMessage(`s${id}`, { text: "late" })
    await flushPromises()
    expect(composer.send).toHaveBeenCalledTimes(1)
  })

  it("keeps what the user has begun to write, sent or not", async () => {
    const onTaken = vi.fn()
    const { chat, composer } = open()
    const { inputText } = composer
    const sent = []
    composer.send.mockImplementation(async () => {
      const said = inputText.value
      sent.push(said)
      await Promise.resolve()
      inputText.value = inputText.value.slice(said.length).trimStart()
    })
    inputText.value = "and then"
    leaveFirstMessage(`s${id}`, { text: "do it", onTaken })
    expect(onTaken).not.toHaveBeenCalled()
    await connect(chat)
    expect([sent, inputText.value]).toEqual([["do it"], "and then"])
    expect(onTaken).toHaveBeenCalledTimes(1)

    composer.send.mockResolvedValue()
    leaveFirstMessage(`s${id}`, { text: "not sent" })
    await flushPromises()
    expect(inputText.value).toBe("not sent\n\nand then")
  })

  it("is only typed when it was left as a draft", async () => {
    leaveFirstMessage(`s${id}`, { text: "look around", send: false })
    const { chat, composer } = open()
    await connect(chat)
    expect(composer.inputText.value).toBe("look around")
    expect(composer.send).not.toHaveBeenCalled()
    expect(composer.focus).toHaveBeenCalledTimes(1)
    expect(composer.select).toHaveBeenCalledTimes(1)
  })

  it("opens no on-screen keyboard for a draft, and takes no cursor for a sent message", async () => {
    vi.stubGlobal("matchMedia", () => ({ matches: true }))
    leaveFirstMessage(`s${id}`, { text: "look around", send: false })
    const { chat, composer } = open()
    await connect(chat)
    expect(composer.inputText.value).toBe("look around")
    vi.unstubAllGlobals()
    leaveFirstMessage(`s${id}`, { text: "do it" })
    await flushPromises()
    expect(composer.send).toHaveBeenCalledTimes(1)
    expect(composer.focus).not.toHaveBeenCalled()
  })

  it("does not go to another session", async () => {
    leaveFirstMessage("other", { text: "not here" })
    const { chat, composer } = open()
    await connect(chat)
    expect(composer.send).not.toHaveBeenCalled()
  })

  it("is nothing when the text is blank", async () => {
    leaveFirstMessage(`s${id}`, { text: "  " })
    const { chat, composer } = open()
    await connect(chat)
    expect(composer.send).not.toHaveBeenCalled()
  })
})
