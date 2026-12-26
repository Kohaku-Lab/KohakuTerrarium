import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

const { session, kept } = vi.hoisted(() => ({ session: {}, kept: { rows: [] } }))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => session }))
vi.mock("@/platform/api/api", async (original) => ({
  ...(await original()),
  terrariumAPI: {
    listTriggers: async () => kept.rows.map((row) => ({ ...row })),
    setCheck: async (_session, _creature, { prompt, ...time }, id) => {
      const row = { trigger_id: id || "trigger_00000001", trigger_type: "SchedulerTrigger" }
      kept.rows = [...kept.rows.filter((one) => one.trigger_id !== id), { ...row, prompt, time }]
    },
    removeCheck: async (_session, _creature, id) => {
      kept.rows = kept.rows.filter((one) => one.trigger_id !== id)
    },
  },
}))

import { useChatStore } from "@/features/chat/store/chat"
import TriggersSection from "@/features/session/settings/TriggersSection.vue"

beforeEach(() => {
  setActivePinia(createPinia())
  session.chat = useChatStore()
  session.sessionId = ref("graph_1")
  session.instance = ref({ session_id: "graph_1", creatures: [{ name: "ann" }] })
  kept.rows = [{ trigger_id: "watch", trigger_type: "ChannelTrigger", time: null, prompt: "" }]
})

it("gives a creature a timed check, changes it and takes it away", async () => {
  const wrapper = mount(TriggersSection)
  await flushPromises()
  const at = (name) => wrapper.find(`[data-test=${name}]`)
  await at("v2-check-add").trigger("click")
  expect(at("v2-check-save").attributes("disabled")).toBeDefined()
  await at("v2-check-text").setValue("Read your rules again.")
  await at("raise-schedule-time").setValue("20")
  await at("v2-check-form").trigger("submit")
  await flushPromises()
  expect(kept.rows[1]).toMatchObject({
    prompt: "Read your rules again.",
    time: { every_minutes: 20 },
  })
  expect(at("v2-check-form").exists()).toBe(false)

  // It is told the same when a tag is touched instead.
  await at("v2-check-edit").trigger("click")
  await at("raise-schedule-kind").find("select").setValue("tag")
  await at("raise-tag").setValue("desk")
  await at("v2-check-form").trigger("submit")
  await flushPromises()
  expect(kept.rows[1]).toMatchObject({
    prompt: "Read your rules again.",
    time: { what: "tag", which: "desk" },
  })
  expect(kept.rows[1].time.every_minutes).toBeUndefined()
  expect(at("v2-settings-checks").text()).toContain("desk")
})

it("opens the form of a timer with its minutes and saves it under its name", async () => {
  kept.rows.push({
    trigger_id: "news",
    trigger_type: "TimerTrigger",
    time: { interval: 300 },
    prompt: "Look.",
  })
  const wrapper = mount(TriggersSection)
  await flushPromises()
  const at = (name) => wrapper.find(`[data-test=${name}]`)
  await at("v2-check-edit").trigger("click")
  expect(at("raise-schedule-time").element.value).toBe("5")
  await at("v2-check-form").trigger("submit")
  await flushPromises()
  expect(kept.rows.at(-1)).toMatchObject({ trigger_id: "news", time: { every_minutes: 5 } })
  await at("v2-check-remove").trigger("click")
  await flushPromises()
  expect(kept.rows.map((one) => one.trigger_id)).toEqual(["watch"])
  expect(at("v2-check-edit").exists()).toBe(false)
})
