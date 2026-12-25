/**
 * ConversationRail busy marks: an agent is busy while it streams OR while its
 * turn waits on its own background jobs; another tab's or an untagged job
 * never marks it busy.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

const raise = vi.hoisted(() => ({ creatureFrom: null }))
vi.mock("@/features/studio/api/api", async (original) => {
  const api = await original()
  return {
    ...api,
    raiseAPI: { ...api.raiseAPI, creatureFrom: (...of) => raise.creatureFrom(...of) },
  }
})

import { _resetWaitingForTests } from "@/features/shell/waiting/useWaiting"
import { useConversationsStore } from "@/features/shell/store/conversations"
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
    const alone = mountRail({}, { creatures: team.slice(0, 1) }).wrapper
    expect(alone.find('[data-test="more-alice"]').exists()).toBe(false)
    alone.unmount()
    const { wrapper } = mountRail({}, { creatures: team })
    await wrapper.get('[data-test="more-bob"]').trigger("click")
    const remove = [...document.querySelectorAll("[role=menuitem]")].at(-1)
    remove.click()
    await flushPromises()
    expect(wrapper.findComponent(RemoveCreature).props("creatureId")).toBe("b")
    wrapper.unmount()
  })
  it("makes a creature of the one in the row, but not of a guest", async () => {
    raise.creatureFrom = vi.fn().mockRejectedValue(new Error("enough"))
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
    await vi.waitFor(() => expect(raise.creatureFrom).toHaveBeenCalledExactlyOnceWith("g1", "a"))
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
        _receivedAt: 5,
      },
    ]
    const openTab = vi.fn()
    const { wrapper } = mountRail({ openTab, processingByTab: { opus: true, tester: true } })
    const lines = wrapper.findAll('[data-test="waiting-line"]')
    expect(lines.map((line) => line.text())).toEqual(["bash: ls"])
    expect(spinning(wrapper, "opus")).toBe(false)
    expect(spinning(wrapper, "tester")).toBe(true)
    await lines[0].trigger("click")
    expect(openTab).toHaveBeenCalledWith("opus")
    wrapper.unmount()
    _resetWaitingForTests()
  })
})
