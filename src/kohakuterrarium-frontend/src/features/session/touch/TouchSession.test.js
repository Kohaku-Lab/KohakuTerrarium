import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import TouchSession from "./TouchSession.vue"
import { awayInstance } from "@/state/sessions/members/creatures"
import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { _resetUIPrefsForTests } from "@/platform/prefs/uiPrefs"

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  _resetUIPrefsForTests()
})

const stubs = {
  ChatTab: true,
  TouchLayers: true,
  TouchHeader: { template: "<div><slot name='title' /></div>" },
}
async function mark(options) {
  const { wrapper } = mountInSession(TouchSession, { stubs, ...options })
  await flushPromises()
  return wrapper.find("[data-test='touch-session-mark']")
}

describe("TouchSession", () => {
  it("marks the session under its name: turning at work, else a still ring, grey when stopped", async () => {
    const quiet = await mark({ chat: phoneChat({ processingByTab: {}, runningJobs: {} }) })
    expect(quiet.find(".border-aquamarine").exists()).toBe(true)

    const busy = await mark({ chat: phoneChat({ processingByTab: { worker: true } }) })
    expect(busy.classes()).toContain("animate-spin")

    const creatures = PHONE_INSTANCE.creatures.map((c) => ({
      ...c,
      running: false,
      status: "stopped",
    }))
    const stopped = await mark({
      instance: { ...PHONE_INSTANCE, creatures },
      chat: phoneChat({ processingByTab: {}, runningJobs: {} }),
    })
    expect(stopped.find(".bg-warm-400").exists()).toBe(true)
  })

  it("is away with its machine, whatever its creatures were doing", async () => {
    const { wrapper } = mountInSession(TouchSession, {
      stubs,
      instance: awayInstance(PHONE_INSTANCE),
      chat: phoneChat({ processingByTab: { worker: true } }),
    })
    await flushPromises()
    expect(wrapper.find("[data-test='touch-session-state']").text()).toBe("away")
    const cloud = wrapper.find("[data-test='touch-session-mark']")
    expect(cloud.classes()).toContain("i-carbon-cloud-offline")
  })

  it("names an open channel under the session and leads to its members", async () => {
    const { wrapper, ctx, chat } = mountInSession(TouchSession, {
      stubs: {
        ...stubs,
        TouchHeader: { template: "<div><slot name='title' /><slot name='actions' /></div>" },
      },
    })
    await flushPromises()
    expect(wrapper.find("[data-test='touch-room-members']").exists()).toBe(false)
    chat.activeTab = "ch:tasks"
    await flushPromises()
    const line = wrapper.find("[data-test='touch-session-state']").text()
    expect(line.replace(/\s+/g, " ")).toBe("# tasks · Work items")
    const button = wrapper.find("[data-test='touch-room-members']")
    expect(button.text()).toBe("2")
    await button.trigger("click")
    expect(ctx.sheet.value).toMatchObject({ kind: "members", payload: { channel: "tasks" } })
  })

  it("says that it loads while only the number of creatures is known", async () => {
    const line = async (instance) => {
      const { wrapper } = mountInSession(TouchSession, { stubs, instance })
      await flushPromises()
      return wrapper.find("[data-test='touch-session-state']").text()
    }
    expect(await line({ id: "g1", creatures: [], creature_count: 2 })).toBe("Loading…")
    expect(await line(PHONE_INSTANCE)).toContain("2 creatures")
  })
})
