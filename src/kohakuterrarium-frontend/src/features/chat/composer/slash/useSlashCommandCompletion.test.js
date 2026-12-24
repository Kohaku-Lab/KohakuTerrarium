import { flushPromises } from "@vue/test-utils"
import { nextTick, reactive, ref } from "vue"
import { describe, expect, it, vi } from "vitest"

import { useSlashCommandCompletion } from "./useSlashCommandCompletion"

describe("useSlashCommandCompletion", () => {
  it("keeps the menu open for a loaded slash query with no matches", async () => {
    const chat = reactive({
      commandInventoryByTab: {
        kohaku: {
          commands: [{ name: "help", aliases: [], description: "Show help" }],
          skills: [],
        },
      },
      loadCommandInventory: vi.fn().mockResolvedValue(undefined),
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("")
    const activeTabKey = ref("kohaku")
    const completion = useSlashCommandCompletion({ chat, inputText, activeTabKey })

    inputText.value = "/missing"
    await nextTick()
    await flushPromises()

    expect(completion.loading.value).toBe(false)
    expect(completion.entries.value).toEqual([])
    expect(completion.open.value).toBe(true)
  })

  it("shows inventory /goal, /btw and enabled skills outside the full command namespace", async () => {
    const chat = reactive({
      commandInventoryByTab: {
        kohaku: {
          commands: [
            { name: "btw", aliases: [], description: "Ask a side question" },
            { name: "model", aliases: ["llm"], description: "Switch model" },
            { name: "goal", aliases: [], description: "Manage goals" },
            { name: "status", aliases: ["info"], description: "Show status" },
            { name: "compact", aliases: [], description: "Compact context" },
          ],
          skills: [
            { name: "MODEL", enabled: true },
            { name: "Info", enabled: true },
            { name: "disabled-review", enabled: false },
            { name: "manual-only", enabled: true, invocation_blocked: true },
            { name: "model-only", enabled: true, user_invocable: false },
            { name: "research", enabled: true },
          ],
        },
      },
      loadCommandInventory: vi.fn().mockResolvedValue(undefined),
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("/")
    const activeTabKey = ref("kohaku")
    const completion = useSlashCommandCompletion({ chat, inputText, activeTabKey })

    await nextTick()

    expect(completion.entries.value.map((entry) => `${entry.type}:${entry.name}`)).toEqual([
      "command:btw",
      "command:goal",
      "skill:manual-only",
      "skill:research",
    ])
    inputText.value = "/bt"
    await nextTick()
    expect(completion.entries.value.map((entry) => entry.name)).toEqual(["btw"])
    completion.choose(completion.entries.value[0])
    expect(inputText.value).toBe("/btw ")
    expect(chat.markSlashTarget).toHaveBeenLastCalledWith(
      expect.objectContaining({ key: "kohaku" }),
      expect.objectContaining({ type: "command", name: "btw" }),
    )
  })

  it("filters the visible /goal and skills without revealing hidden commands", async () => {
    const chat = reactive({
      commandInventoryByTab: {
        kohaku: {
          commands: [
            { name: "goal", aliases: [], description: "Manage goals" },
            { name: "status", aliases: ["info"], description: "Show status" },
          ],
          skills: [{ name: "research", enabled: true }],
        },
      },
      loadCommandInventory: vi.fn().mockResolvedValue(undefined),
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("/go")
    const activeTabKey = ref("kohaku")
    const completion = useSlashCommandCompletion({ chat, inputText, activeTabKey })

    await nextTick()
    expect(completion.entries.value.map((entry) => entry.name)).toEqual(["goal"])

    inputText.value = "/stat"
    await nextTick()
    expect(completion.entries.value).toEqual([])

    inputText.value = "/sea"
    await nextTick()
    expect(completion.entries.value.map((entry) => entry.name)).toEqual(["research"])
  })

  it("dismisses the current query until the input changes or the menu is reopened", async () => {
    const chat = reactive({
      commandInventoryByTab: {
        kohaku: {
          commands: [{ name: "goal", aliases: [], description: "Manage goals" }],
          skills: [],
        },
      },
      loadCommandInventory: vi.fn().mockResolvedValue(undefined),
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("/")
    const activeTabKey = ref("kohaku")
    const completion = useSlashCommandCompletion({ chat, inputText, activeTabKey })

    await nextTick()
    expect(completion.open.value).toBe(true)

    completion.dismiss()
    await nextTick()
    expect(completion.open.value).toBe(false)
    expect(chat.markSlashTarget).toHaveBeenLastCalledWith(
      { key: "kohaku", creature: "kohaku", type: "creature" },
      null,
    )

    inputText.value = "/go"
    await nextTick()
    expect(completion.open.value).toBe(true)

    completion.dismiss()
    expect(completion.open.value).toBe(false)
    completion.reopen()
    expect(completion.open.value).toBe(true)
  })

  it("keeps the pending load's state when a superseded load fails", async () => {
    let rejectOld
    let rejectCurrent
    const loadCommandInventory = vi
      .fn()
      .mockImplementationOnce(() => new Promise((_resolve, reject) => (rejectOld = reject)))
      .mockImplementationOnce(() => new Promise((_resolve, reject) => (rejectCurrent = reject)))
    const chat = reactive({
      commandInventoryByTab: {
        kohaku: {
          commands: [{ name: "goal", aliases: [], description: "Manage goals" }],
          skills: [],
        },
        reviewer: { commands: [], skills: [] },
      },
      _instanceGeneration: 1,
      loadCommandInventory,
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("/")
    const activeTabKey = ref("kohaku")
    const completion = useSlashCommandCompletion({ chat, inputText, activeTabKey })

    inputText.value = "/g"
    await nextTick()
    expect(loadCommandInventory).toHaveBeenCalledTimes(1)

    activeTabKey.value = "reviewer"
    await nextTick()
    expect(loadCommandInventory).toHaveBeenCalledTimes(2)
    expect(completion.loading.value).toBe(true)

    rejectOld(new Error("old tab failed"))
    await flushPromises()
    expect(completion.loading.value).toBe(true)
    expect(completion.error.value).toBe(null)

    rejectCurrent(new Error("current tab failed"))
    await flushPromises()
    expect(completion.loading.value).toBe(false)
    expect(completion.error.value).toBe("current tab failed")
  })

  it("reloads the inventory through the store when the instance generation changes", async () => {
    const loadCommandInventory = vi.fn().mockResolvedValue(undefined)
    const chat = reactive({
      commandInventoryByTab: { kohaku: { commands: [], skills: [] } },
      _instanceGeneration: 1,
      loadCommandInventory,
      markSlashTarget: vi.fn(),
    })
    const inputText = ref("/")
    const activeTabKey = ref("kohaku")
    useSlashCommandCompletion({ chat, inputText, activeTabKey })

    inputText.value = "/g"
    await nextTick()
    expect(loadCommandInventory).toHaveBeenCalledTimes(1)

    chat._instanceGeneration = 2
    await nextTick()
    expect(loadCommandInventory).toHaveBeenCalledTimes(2)
    expect(loadCommandInventory).toHaveBeenLastCalledWith(
      { key: "kohaku", creature: "kohaku", type: "creature" },
      { force: false },
    )
  })
})
