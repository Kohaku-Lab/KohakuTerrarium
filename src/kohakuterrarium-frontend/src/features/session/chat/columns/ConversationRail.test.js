/**
 * ConversationRail busy marks: an agent is busy while it streams OR while its
 * turn waits on its own background jobs; another tab's or an untagged job
 * never marks it busy.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

import { openStudioWith } from "@/state/tabs/studioDoor"
import { _resetWaitingForTests } from "@/features/waiting/useWaiting"
import { useConversationsStore } from "@/state/sessions/conversations"
import RemoveCreature from "@/features/session/status/RemoveCreature.vue"
import ConversationRail from "./ConversationRail.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

function mountRail(chatState, instanceState = {}, configure = () => {}) {
  const chat = reactive({
    activeTab: "idle",
    unreadCounts: {},
    processingByTab: {},
    runningJobs: {},
    openTab: () => {},
    ...chatState,
  })
  const instance = ref({
    id: "g1",
    creatures: [
      { name: "tester", running: true },
      { name: "opus", running: true },
      { name: "idle", running: true },
    ],
    channels: [],
    ...instanceState,
  })
  const Host = defineComponent({
    setup() {
      const ctx = createSessionV2({ instance, instanceId: ref("g1"), chat })
      configure(ctx)
      provideSessionV2(ctx)
      return () => h(ConversationRail)
    },
  })
  return { wrapper: mount(Host), chat }
}

const spinning = (wrapper, key) =>
  wrapper.find(`[data-test="switch-${key}"]`).find(".i-carbon-circle-dash").exists()

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("ConversationRail busy marks", () => {
  it("renames channel and creature labels using their source objects", async () => {
    const creature = { name: "alice", creature_id: "a", running: true }
    const channel = { name: "team", direct: false }
    const renameCreature = vi.fn()
    const renameChannel = vi.fn()
    const { wrapper } = mountRail({}, { creatures: [creature], channels: [channel] }, (ctx) => {
      ctx.renameCreature = renameCreature
      ctx.renameChannel = renameChannel
    })
    try {
      for (const [key, name, rename, source] of [
        ["ch:team", "crew", renameChannel, channel],
        ["alice", "bob", renameCreature, creature],
      ]) {
        const row = wrapper.get(`[data-test="switch-${key}"]`)
        await row.get(".truncate").trigger("dblclick")
        await row.get("input").setValue(name)
        await row.get("input").trigger("keydown", { key: "Enter" })
        await flushPromises()
        expect(rename).toHaveBeenCalledExactlyOnceWith(source, name)
      }
    } finally {
      wrapper.unmount()
    }
  })
  it("asks before it removes the creature of the row, and never offers it for the last one", async () => {
    const team = [
      { name: "alice", creature_id: "a", running: true },
      { name: "bob", creature_id: "b", running: true },
    ]
    const removal = () => document.querySelector("[role=menuitem] .i-carbon-trash-can")
    const alone = mountRail({}, { creatures: team.slice(0, 1) }).wrapper
    await alone.get('[data-test="more-alice"]').trigger("click")
    expect(document.querySelectorAll("[role=menuitem]").length).toBeGreaterThan(0)
    expect(removal()).toBeNull()
    // Once it is saved, the whole conversation can go.
    useConversationsStore().rows = [
      { runtime_id: "g1", saved_name: "kept", is_live: true, creatures: [] },
    ]
    await flushPromises()
    expect(removal().closest("button").textContent).toContain("Delete this conversation")
    removal().closest("button").click()
    await vi.waitUntil(() => document.querySelector(".el-message-box"))
    expect(document.querySelector(".el-message-box").textContent).toContain("Delete")
    document.querySelector(".el-message-box__headerbtn, .el-message-box__btns button").click()
    alone.unmount()
    const { wrapper } = mountRail({}, { creatures: team })
    await wrapper.get('[data-test="more-bob"]').trigger("click")
    removal().closest("button").click()
    await flushPromises()
    expect(wrapper.findComponent(RemoveCreature).props("creatureId")).toBe("b")
    wrapper.unmount()
  })
  it("makes a creature of the one in the row, but not of a guest", async () => {
    const makeCreature = vi.fn()
    openStudioWith({ makeCreature })
    const creatures = [
      { name: "alice", creature_id: "a", running: true },
      { name: "claude", creature_id: "c", running: true, guest: true },
    ]
    const { wrapper } = mountRail({}, { creatures })
    const offers = async (name) => {
      await wrapper.get(`[data-test="switch-${name}"]`).trigger("contextmenu")
      return [...document.querySelectorAll("[role=menuitem]")].filter((one) =>
        one.querySelector(".i-carbon-bee"),
      )
    }
    expect(await offers("claude")).toEqual([])
    ;(await offers("alice"))[0].click()
    expect(makeCreature).toHaveBeenCalledExactlyOnceWith("g1", "a")
    wrapper.unmount()
  })
  it("marks an agent busy while its turn waits on its own background jobs", () => {
    const { wrapper } = mountRail({
      processingByTab: { opus: true },
      runningJobs: {
        job_a: { name: "worker", tab: "tester" },
        job_untagged: { name: "bash" },
      },
    })

    expect(spinning(wrapper, "tester")).toBe(true)
    expect(spinning(wrapper, "opus")).toBe(true)
    expect(spinning(wrapper, "idle")).toBe(false)
  })
})

describe("ConversationRail waiting marks", () => {
  it("shows what an agent asks under its name, over its busy mark, and opens it on click", async () => {
    _resetWaitingForTests()
    useConversationsStore().rows = [
      {
        runtime_id: "g1",
        is_live: true,
        waiting: ["opus"],
        asks: [{ creature: "opus", tool: "bash", text: "ls", count: 1 }],
        questions: [
          { id: "q1", creature: "tester", text: "Which jar?", wait: false },
          { id: "q2", creature: "idle", text: "Blue?", wait: false },
        ],
        _receivedAt: 5,
      },
    ]
    const openTab = vi.fn()
    const { wrapper } = mountRail({ openTab, processingByTab: { opus: true, tester: true } })
    const lines = wrapper.findAll('[data-test="waiting-line"]')
    expect(lines.map((line) => line.text())).toEqual(["Which jar?", "bash: ls", "Blue?"])
    // Amber is only for the one who stands still; who works on or rests has it grey.
    const sign = (name) => wrapper.get(`[data-test="switch-${name}"]`).find(".i-carbon-help")
    expect(sign("opus").classes().join(" ")).toContain("amber")
    expect(sign("idle").classes().join(" ")).not.toContain("amber")
    expect(spinning(wrapper, "opus")).toBe(false)
    expect(spinning(wrapper, "tester")).toBe(true)
    await lines[1].trigger("click")
    expect(openTab).toHaveBeenCalledWith("opus")
    wrapper.unmount()
    _resetWaitingForTests()
  })
})
