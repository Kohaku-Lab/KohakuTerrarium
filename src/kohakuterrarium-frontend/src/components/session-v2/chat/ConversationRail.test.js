/**
 * ConversationRail busy marks: an agent is busy while it streams OR while its
 * turn waits on its own background jobs; another tab's or an untagged job
 * never marks it busy.
 */

import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

import ConversationRail from "./ConversationRail.vue"
import { createSessionV2, provideSessionV2 } from "@/components/session-v2/model/sessionContext"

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

  it("clears the mark once the agent's background jobs finish", async () => {
    const { wrapper, chat } = mountRail({ runningJobs: { job_a: { tab: "tester" } } })
    expect(spinning(wrapper, "tester")).toBe(true)

    delete chat.runningJobs.job_a
    await wrapper.vm.$nextTick()

    expect(spinning(wrapper, "tester")).toBe(false)
  })

  it("shows the same busy mark in the collapsed rail", async () => {
    localStorage.setItem("kt.v2.rail.collapsed", "1")
    const { wrapper } = mountRail({ runningJobs: { job_a: { tab: "tester" } } })

    expect(spinning(wrapper, "tester")).toBe(true)
    expect(spinning(wrapper, "idle")).toBe(false)
  })
})
