import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { PHONE_INSTANCE, mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import ChatFolder from "./ChatFolder.vue"

vi.mock("@/platform/api/api", async (importOriginal) => {
  const real = await importOriginal()
  return {
    ...real,
    configAPI: { ...real.configAPI, getModels: async () => [] },
    terrariumAPI: { ...real.terrariumAPI, getAsking: async () => ({ asks: null }) },
  }
})

const waits = vi.hoisted(() => ({ asks: null }))
vi.mock("@/features/session/model/useSessionWaits", async () => {
  const { ref } = await import("vue")
  waits.asks = ref([])
  return { useSessionWaits: () => ({ asks: waits.asks, left: ref([]) }) }
})

const composer = { compact: vi.fn(), clear: vi.fn() }
const jobsOf = (n) =>
  Object.fromEntries(Array.from({ length: n }, (_, i) => [`j${i}`, { name: "bash", tab: "root" }]))
const alone = {
  ...PHONE_INSTANCE,
  creatures: [{ name: "lead", status: "running", max_context: 1000 }],
  channels: [],
}
const crew = (n) => ({
  ...alone,
  creatures: Array.from({ length: n }, (_, i) => ({
    name: `c${i}`,
    status: "running",
    max_context: 1000,
  })),
})
const many = {
  ...PHONE_INSTANCE,
  creatures: Array.from({ length: 12 }, (_, i) => ({ name: `c${i}`, status: "running" })),
  channels: [],
}

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  waits.asks.value = []
})

function folder({ instance = PHONE_INSTANCE, chat, tabKey = "root" } = {}) {
  const mounted = mountInSession(ChatFolder, {
    props: { tabKey, composer },
    instance,
    chat: phoneChat(chat),
  })
  const button = mounted.wrapper.get("[data-test='chat-folder']")
  const open = async () => {
    await button.trigger("click")
    await flushPromises()
  }
  const fields = () =>
    mounted.wrapper.findAll(".kt-folder__field").map((one) => one.attributes("data-test"))
  return { ...mounted, button, open, fields }
}

describe("the folder of what goes on in a chat", () => {
  it.each([
    [
      "one alone",
      { instance: alone, chat: { unreadCounts: {}, runningJobs: jobsOf(2) } },
      ["folder-context", "folder-compact", "folder-clear"],
      ["Context 0 of 1,000", "Jobs 2"],
    ],
    [
      "a team, seen from one of it",
      { instance: crew(5), tabKey: "c0", chat: { unreadCounts: { c4: 1 } } },
      ["folder-tab-c4", "folder-tab-c1", "folder-tab-c2", "folder-context"],
      ["5 creatures"],
    ],
    [
      "a channel with news elsewhere",
      { tabKey: "ch:tasks" },
      ["folder-tab-worker", "folder-tab-root"],
      ["2 creatures", "3"],
    ],
  ])("shows closed, small, what is in it: %s", async (_, given, signs, words) => {
    const { wrapper, button, open, fields } = folder(given)
    const shown = wrapper.findAll("[data-tiny]").map((one) => one.attributes("data-tiny"))
    expect(shown).toEqual(signs)
    for (const word of words) expect(button.attributes("aria-label")).toContain(word)
    await open()
    expect(fields()).toEqual(expect.arrayContaining(shown))
  })

  it("has a field for each conversation, first for who waits for the user", async () => {
    const few = folder()
    await few.open()
    expect(few.fields().slice(0, 3)).toEqual([
      "folder-tab-root",
      "folder-tab-worker",
      "folder-tab-ch:tasks",
    ])
    await few.wrapper.get("[data-test='folder-tab-worker']").trigger("click")
    expect(few.chat.activeTab).toBe("worker")
    expect(few.fields()).toEqual([])

    waits.asks.value = [{ who: "c7" }]
    const crowd = folder({ instance: many, tabKey: "c0" })
    expect(crowd.button.classes()).toContain("is-asking")
    expect(crowd.wrapper.get("[data-tiny]").attributes("data-tiny")).toBe("folder-tab-c7")
    await crowd.open()
    const team = crowd.fields().filter((id) => id.startsWith("folder-tab-"))
    expect(team).toHaveLength(12)
    expect(team[0]).toBe("folder-tab-c7")
    await crowd.wrapper.get("[data-test='folder-asks']").trigger("click")
    expect(crowd.chat.activeTab).toBe("c7")
  })

  it("speaks of jobs only while some run, and leads to the lists there are", async () => {
    const quiet = folder({ instance: alone })
    await quiet.open()
    expect(quiet.fields()).not.toContain("folder-jobs")
    await quiet.wrapper.get("[data-test='folder-compact']").trigger("click")
    expect(composer.compact).toHaveBeenCalledTimes(1)

    const busy = folder({ instance: alone, chat: { runningJobs: jobsOf(1) } })
    await busy.open()
    await busy.wrapper.get("[data-test='folder-jobs']").trigger("click")
    expect(busy.ctx.widget.value).toBe("jobs")
  })

  it("says where a creature works, and that its place does not answer", async () => {
    const at = (state) => ({ base: "ssh:me@shed", label: "Shed", folder: "~/work", state })
    const team = (state) => ({
      ...PHONE_INSTANCE,
      creatures: PHONE_INSTANCE.creatures.map((one) =>
        one.name === "lead" ? { ...one, works_at: at(state) } : one,
      ),
    })
    const near = folder({ instance: team("open"), chat: { unreadCounts: {} } })
    await near.open()
    expect(near.wrapper.get("[data-test='folder-tab-root']").text()).toContain("Shed")
    expect(near.wrapper.get("[data-test='folder-tab-worker']").text()).not.toContain("Shed")
    await near.wrapper.get("[data-test='folder-place']").trigger("click")
    expect(near.ctx.settingsSection.value).toBe("workspace")

    // Seen from the chat of another one, too.
    const lost = folder({ instance: team("lost"), chat: { unreadCounts: {} }, tabKey: "worker" })
    const face = lost.wrapper.get("[data-tiny='folder-tab-root'] [data-state]")
    expect(face.attributes("data-state")).toBe("away")
    expect(lost.button.attributes("aria-label")).toContain("away")
    await lost.open()
    expect(lost.wrapper.get("[data-test='folder-tab-root']").text()).toContain("away")
    expect(lost.fields()).not.toContain("folder-place")
  })
})
