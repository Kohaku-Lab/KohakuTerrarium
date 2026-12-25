/** The "/" menu in the session's composer: what choosing an entry does to the draft, the chat and the session. */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { computed, defineComponent, h, ref } from "vue"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

import { commandPages } from "@/features/session/chat/slash/commandPages"
import { useComposerSend } from "@/features/session/chat/useComposerSend"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useSectionTarget } from "@/features/session/settings/useSectionTarget"
import { useAccessStore } from "@/platform/hosts/access"
import { useChatStore } from "@/features/chat/store/chat"
import { consumeDirectOpen } from "@/features/settings/store/settingsNav"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { terrariumAPI } from "@/platform/api/api"
import { LAYOUT_EVENTS, onLayoutEvent } from "@/features/shell/palette/layoutEvents"

const NAMES = [
  "btw",
  "clear",
  "drives",
  "env",
  "exit",
  "jobs",
  "model",
  "regen",
  "settings",
  "spawn",
  "status",
  "stop",
  "system_prompt",
  "workspace",
]
const phone = ref(false)
const conversation = ref("alice")
const stop = vi.fn()
let wrapper, chat, ctx, composer, run, settingsTarget

beforeEach(async () => {
  localStorage.clear()
  setActivePinia(createPinia())
  phone.value = false
  conversation.value = "alice"
  chat = useChatStore("slash-menu")
  chat._instanceId = chat._instanceGraphId = "g1"
  chat.tabs = ["alice", "bob"]
  chat.activeTab = "alice"
  chat.messagesByTab = { alice: [], bob: [] }
  chat._ws = { readyState: WebSocket.OPEN, send: vi.fn() }
  vi.spyOn(terrariumAPI, "getCreatureCommandInventory").mockResolvedValue({
    commands: NAMES.map((name) => ({
      name,
      aliases: name === "workspace" ? ["pwd"] : [],
      source: "builtin",
      origin: null,
    })),
    skills: [{ name: "review", enabled: true }],
  })
  run = vi.spyOn(terrariumAPI, "executeCreatureCommand").mockResolvedValue({ output: "done" })
  wrapper = mount(
    defineComponent({
      setup() {
        const instance = ref({
          id: "g1",
          creatures: [{ name: "alice" }, { name: "bob" }],
          channels: [],
        })
        ctx = provideSessionV2(
          createSessionV2({ instance, instanceId: ref("g1"), chat, phone, stop }),
        )
        settingsTarget = useSectionTarget(ctx)
        const tabKey = computed(() => conversation.value)
        composer = useComposerSend({ chat, tabKey, instance, pages: commandPages(ctx, tabKey) })
        return () => h("div")
      },
    }),
  )
  composer.inputText.value = "/"
  await flushPromises()
})
afterEach(() => {
  wrapper.unmount()
  chat._cleanup()
  vi.restoreAllMocks()
  stop.mockClear()
})

async function pick(name, how) {
  const entry = composer.slash.entries.value.find((row) => row.name === name)
  await composer.pick(entry, how)
  await flushPromises()
}
async function enter(text) {
  composer.inputText.value = text
  await flushPromises()
  await composer.send()
  await flushPromises()
}

describe("the slash menu of a session", () => {
  it("lists every command of the creature and its skills", () => {
    expect(composer.slash.entries.value.map((entry) => entry.name).sort()).toEqual(
      [...NAMES, "review"].sort(),
    )
  })

  it.each([
    ["status", () => ctx.tab.value, "status"],
    ["system_prompt", () => [ctx.tab.value, ctx.debugView.value].join(), "debug,prompt"],
    ["workspace", () => [ctx.tab.value, ctx.settingsSection.value].join(), "settings,workspace"],
    ["env", () => [ctx.tab.value, ctx.settingsSection.value].join(), "settings,env"],
    ["jobs", () => ctx.widget.value, "jobs"],
    ["spawn", () => ctx.addKind.value, "creature"],
    ["settings", () => useTabsStore().byId.settings?.kind, "settings"],
    ["exit", () => stop.mock.calls.length, 1],
  ])("/%s opens its place and sends nothing", async (name, where, expected) => {
    await pick(name)
    expect(where()).toBe(expected)
    expect(composer.inputText.value).toBe("")
    expect(run).not.toHaveBeenCalled()
    expect(chat._ws.send).not.toHaveBeenCalled()
  })

  it("asks the server where the place is closed to a limited account", async () => {
    useAccessStore().limited = true
    await flushPromises()
    await pick("env")
    expect(ctx.tab.value).toBe("chat")
    expect(composer.inputText.value).toBe("/env ")
    await enter("/env")
    expect(run.mock.calls).toEqual([["g1", "alice", "env", "", "/env"]])
    composer.inputText.value = "/"
    await flushPromises()
    await pick("status")
    expect(ctx.tab.value).toBe("status")
  })

  it("leaves an open widget open", async () => {
    ctx.openWidget("jobs")
    await pick("jobs")
    expect(ctx.widget.value).toBe("jobs")
  })

  it("opens the model picker of this session, on a phone its sheet for the creature", async () => {
    const asked = vi.fn()
    const off = onLayoutEvent(LAYOUT_EVENTS.MODEL_CONFIG_OPEN, (event) => asked(event.detail))
    await pick("model")
    expect(asked).toHaveBeenCalledExactlyOnceWith({ instanceId: "g1", tab: "alice" })
    phone.value = true
    composer.inputText.value = "/"
    await flushPromises()
    await pick("model")
    off()
    expect(asked).toHaveBeenCalledOnce()
    expect(ctx.sheet.value).toMatchObject({ kind: "model", payload: { agent: "alice" } })
  })

  it("goes straight to the section on a phone", async () => {
    phone.value = true
    await pick("workspace")
    expect(ctx.tab.value).toBe("settings")
    expect(consumeDirectOpen()).toBe(true)
  })

  it("opens for the creature of its own conversation and keeps no draft there", async () => {
    conversation.value = "bob"
    await flushPromises()
    composer.inputText.value = "/"
    await flushPromises()
    await pick("workspace")
    expect(chat.activeTab).toBe("bob")
    expect(settingsTarget.value).toBe("bob")
    expect(localStorage.getItem("kt.chat.draft.g1.bob")).toBeNull()
  })

  it("runs a command that takes nothing, and leaves one that does to be written", async () => {
    await pick("regen")
    expect(run.mock.calls).toEqual([["g1", "alice", "regen", "", "/regen"]])
    expect(composer.inputText.value).toBe("")

    composer.inputText.value = "/"
    await flushPromises()
    await pick("stop")
    expect(composer.inputText.value).toBe("/stop ")
    expect(run).toHaveBeenCalledOnce()
  })

  it("only writes the name when it is completed with Tab", async () => {
    await pick("status", { complete: true })
    expect(composer.inputText.value).toBe("/status ")
    expect(ctx.tab.value).toBe("chat")
    await composer.send()
    await flushPromises()
    expect(run.mock.calls).toEqual([["g1", "alice", "status", "", "/status"]])
  })

  it("runs what was written out in full, and its arguments", async () => {
    await enter("/stop")
    expect(run.mock.lastCall).toEqual(["g1", "alice", "stop", "", "/stop"])
    await enter("/workspace D:/work")
    expect(run.mock.lastCall).toEqual(["g1", "alice", "workspace", "D:/work", "/workspace D:/work"])
    expect(ctx.tab.value).toBe("chat")
    await enter("/usr/bin is a folder")
    expect(run).toHaveBeenCalledTimes(2)
    expect(chat._ws.send).toHaveBeenCalledOnce()
  })

  it("moves what is used to the top, also for the next visit", async () => {
    await enter("/pwd D:/work")
    await enter("/pwd D:/other")
    composer.inputText.value = "/"
    await flushPromises()
    expect(composer.slash.entries.value[0]).toMatchObject({ name: "workspace", group: "used" })
    expect(JSON.parse(localStorage.getItem("kt.v2.slash.used"))).toEqual({ "command:workspace": 2 })
  })
})
