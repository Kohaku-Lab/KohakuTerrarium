import { flushPromises, mount } from "@vue/test-utils"
import { ElMessage, ElMessageBox } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { computed, defineComponent, h, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/state/machines/cluster"
import { terrariumAPI } from "@/platform/api/api"
import { useComposerSend } from "./useComposerSend"

let wrapper
let chat
let composer
let command

beforeEach(() => {
  setActivePinia(createPinia())
  chat = useChatStore("commands-v2")
  chat._instanceId = chat._instanceGraphId = "graph"
  chat.activeTab = "root"
  chat.tabs = ["root"]
  chat.messagesByTab = { root: [] }
  chat._ws = { readyState: WebSocket.OPEN, send: vi.fn() }
  vi.spyOn(terrariumAPI, "getCreatureCommandInventory").mockResolvedValue({
    commands: ["clear", "regen", "status"].map((name) => ({ name, aliases: [] })),
    skills: [],
  })
  command = vi.spyOn(terrariumAPI, "executeCreatureCommand")
  wrapper = mount(
    defineComponent({
      setup() {
        composer = useComposerSend({
          chat,
          tabKey: computed(() => chat.activeTab),
          instance: ref({ id: "graph" }),
        })
        return () => h("div")
      },
    }),
  )
})
afterEach(() => {
  wrapper.unmount()
  vi.restoreAllMocks()
})

const type = (text) => {
  composer.inputText.value = text
  return composer.send()
}
const boxes = () => chat.messagesByTab.root.map((m) => [m.role, m.command, m.content || m.error])

describe("commands typed in the v2 composer", () => {
  it("asks before clearing, and shows only what was done", async () => {
    const question = {
      output: "Clear 4 messages?",
      data: { type: "confirm", message: "Clear?", action: "clear", action_args: "--force" },
    }
    const ask = vi.spyOn(ElMessageBox, "confirm")

    command.mockResolvedValueOnce(question)
    ask.mockRejectedValueOnce("cancel")
    await type("/clear")
    expect(command.mock.calls).toEqual([["graph", "root", "clear", "", "/clear"]])
    expect(boxes()).toEqual([])
    expect(chat._pendingCommandResultContextsByTab.root).toBeUndefined()

    command.mockResolvedValueOnce(question).mockResolvedValueOnce({
      output: "Conversation cleared",
      data: { type: "notify", message: "Context cleared" },
    })
    ask.mockResolvedValueOnce("confirm")
    await type("/clear")
    expect(command.mock.lastCall).toEqual(["graph", "root", "clear", "--force"])
    expect(boxes()).toEqual([["command_result", "/clear", "Conversation cleared"]])
    expect(chat._ws.send).not.toHaveBeenCalled()
  })

  it("sends to a machine that is away, and only then without a connection", async () => {
    chat._ws = { readyState: WebSocket.CLOSED }
    const send = vi.spyOn(chat, "send").mockResolvedValue()
    await type("while you are gone")
    expect(send).not.toHaveBeenCalled()

    chat.sessionInfo = { ...chat.sessionInfo, homeNode: "desk" }
    const away = [{ nodeId: "desk", since: 1, sessions: ["graph"] }]
    useClusterStore().$patch({ mode: "lab-host", away })
    await flushPromises()
    expect(composer.placeholder.value).toContain("desk gets it once it is back")
    await type("while you are gone")
    expect(send).toHaveBeenCalledOnce()
  })

  it("promises nothing for a creature of this computer whose file cannot be read", async () => {
    const missed = (home_node) => ({
      creatures: [{ name: "root", status: "away", home_node, notBack: { error: "damaged" } }],
    })
    const waits = "root gets it once it is back"
    chat._noteAway(missed("desk"))
    expect(composer.placeholder.value).toContain(waits)
    chat._noteAway(missed("_host"))
    expect(composer.placeholder.value).toContain("Not reachable")
    // What the server refuses was a message, which stays in the box.
    const said = vi.spyOn(ElMessage, "error").mockImplementation(() => {})
    vi.spyOn(console, "error").mockImplementation(() => {})
    vi.spyOn(chat, "send").mockRejectedValue(new Error("the file is damaged"))
    await type("Are you there?")
    expect(said.mock.calls).toEqual([["Not sent: the file is damaged"]])
    expect(composer.inputText.value).toBe("Are you there?")
    chat._noteAway(missed("desk"))
    expect(composer.placeholder.value).toContain(waits)
  })

  it("sends the next message while a command still runs its turn", async () => {
    let finish
    command.mockReturnValueOnce(new Promise((resolve) => (finish = resolve)))
    const running = type("/regen")
    await flushPromises()
    expect(composer.inputText.value).toBe("")
    await type("and one more thing")
    expect(chat._ws.send).toHaveBeenCalledOnce()
    finish({ error: "nothing to regenerate" })
    await running
    expect(boxes()).toContainEqual(["command_result", "/regen", "nothing to regenerate"])
  })
})
