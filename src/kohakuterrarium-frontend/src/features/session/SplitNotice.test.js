import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"

const live = vi.hoisted(() => ({ sessions: {} }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  sessionAPI: {
    getActive: async (id) => {
      const found = Object.values(live.sessions).find((s) => s.members.includes(id))
      if (!found) throw new Error("404")
      return found
    },
  },
}))

import SplitNotice from "./SplitNotice.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const creature = (name) => ({ name, creature_id: `${name}_1` })
const session = (id, names, channels) => ({
  id,
  graph_id: id,
  creatures: names.map(creature),
  channels: channels.map((name) => ({ name, direct: names.includes(name) })),
})
const there = (id, names, channels) => ({
  ...session(id, names, channels),
  session_id: id,
  members: names.map((name) => `${name}_1`),
})

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  live.sessions = {}
})

function open(instance) {
  const shown = ref(instance)
  const Host = defineComponent({
    setup() {
      const chat = { messagesByTab: {} }
      provideSessionV2(
        createSessionV2({ instance: computed(() => shown.value), instanceId: ref("g1"), chat }),
      )
      return () => h(SplitNotice)
    },
  })
  const wrapper = mount(Host)
  const notices = () => wrapper.findAll("[data-test=split-notice] p").map((p) => p.text())
  return { shown, wrapper, notices }
}

const team = () =>
  session("g1", ["keeper", "writer", "scout"], ["design", "findings", "keeper", "scout"])

it("says where creatures and channels went, and leads there", async () => {
  const { shown, wrapper, notices } = open(team())
  live.sessions.g2 = there("g2", ["scout"], ["findings", "scout"])
  shown.value = session("g1", ["keeper"], ["design", "keeper"])
  await flushPromises()
  // The removed writer is in no session: nothing to say of it here.
  expect(notices()).toEqual(["scout and #findings now live in a session of their own"])
  await wrapper.find("[data-test=split-open]").trigger("click")
  expect(useTabsStore().tabs.map((tab) => tab.target)).toContain("g2")
  expect(notices()).toEqual([])
})

it("stays until it is closed or they are back, and says nothing of other changes", async () => {
  const { shown, wrapper, notices } = open(team())
  shown.value = session("g1", ["keeper", "scout"], ["design"])
  await flushPromises()
  expect(notices()).toEqual([])

  live.sessions.g2 = there("g2", ["scout"], [])
  shown.value = session("g1", ["keeper"], ["design"])
  await flushPromises()
  shown.value = session("g1", ["keeper"], ["design", "new"])
  await flushPromises()
  expect(notices()).toEqual(["scout now lives in a session of its own"])
  shown.value = session("g1", ["keeper", "scout"], ["design"])
  await flushPromises()
  expect(notices()).toEqual([])

  shown.value = session("g1", ["keeper"], ["design"])
  await flushPromises()
  await wrapper.find("[data-test=split-close]").trigger("click")
  expect(notices()).toEqual([])
  // Another session shown in the same place is no change of this one.
  shown.value = session("g7", ["ann"], [])
  await flushPromises()
  expect(notices()).toEqual([])
})
