import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"
import { computed, defineComponent, h, ref } from "vue"

import StandingNotes from "./StandingNotes.vue"
import { createSessionV2, provideSessionV2 } from "@/features/session/model/sessionContext"

const api = vi.hoisted(() => ({ toggle: vi.fn(), useAllParts: vi.fn() }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return {
    ...real,
    moduleAPI: { ...real.moduleAPI, toggle: api.toggle },
    sessionAPI: { ...real.sessionAPI, useAllParts: api.useAllParts },
  }
})

const TOOL = { kind: "tool", name: "measure", runs: "C:/far/measure.py:Measure" }
const SERVER = { kind: "mcp_server", name: "ledger", runs: "python C:/far/ledger.py" }
const guard = (more = {}) => ({
  kind: "guard",
  plugin: "sandbox",
  error: "the rules cannot be read",
  locked: false,
  within: "",
  ...more,
})
const leftOut = (...parts) => ({ kind: "left_out", parts })
const creature = (name, ...standing) => ({ name, creature_id: `${name}_1`, standing })

beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  vi.clearAllMocks()
})

function open(id, ...creatures) {
  const shown = ref({ id, creatures })
  const refresh = vi.fn()
  const Host = defineComponent({
    setup() {
      const chat = { messagesByTab: {} }
      const instance = computed(() => shown.value)
      provideSessionV2(createSessionV2({ instance, instanceId: ref(id), chat, refresh }))
      return () => h(StandingNotes)
    },
  })
  const wrapper = mount(Host)
  const all = (what) => wrapper.findAll(`[data-test=standing-${what}]`)
  return { shown, wrapper, all, refresh }
}

it("lists once what two creatures go without, and one press uses all of it", async () => {
  const { all, refresh, shown } = open(
    "g1",
    creature("alice", leftOut(TOOL, SERVER)),
    creature("bob", leftOut(TOOL)),
  )
  const said = all("part").map((row) => row.text())
  expect(said).toHaveLength(2)
  expect(said[0]).toContain(TOOL.runs)
  expect(said[1]).toContain(SERVER.runs)
  api.useAllParts.mockRejectedValueOnce({ response: { data: { detail: "still at work" } } })
  await all("use-all")[0].trigger("click")
  await flushPromises()
  expect(all("error")[0].text()).toBe("still at work")
  expect(all("part")).toHaveLength(2)
  api.useAllParts.mockResolvedValue({ session_id: "g1" })
  await all("use-all")[0].trigger("click")
  await flushPromises()
  expect(api.useAllParts).toHaveBeenLastCalledWith("g1")
  expect(refresh).toHaveBeenCalled()
  shown.value = { id: "g1", creatures: [creature("alice"), creature("bob")] }
  await flushPromises()
  expect(all("left-out")).toHaveLength(0)
})

it("keeps a folded list folded in that session, and the press in reach", async () => {
  const first = open("g1", creature("alice", leftOut(TOOL)))
  await first.all("fold")[0].trigger("click")
  const again = open("g1", creature("alice", leftOut(TOOL)))
  expect([again.all("part").length, again.all("use-all").length]).toEqual([0, 1])
  expect(open("g2", creature("alice", leftOut(TOOL))).all("part")).toHaveLength(1)
})

it("switches off a guard that fails, where it can be switched off", async () => {
  const { all } = open("g1", creature("alice", guard()))
  expect(all("guard")[0].text()).toContain("the rules cannot be read")
  api.toggle.mockResolvedValue({})
  await all("off")[0].trigger("click")
  await flushPromises()
  expect(api.toggle).toHaveBeenCalledWith("g1", "alice_1", "plugin", "sandbox", false)
  for (const more of [{ locked: true }, { within: "explore" }]) {
    const stuck = open("g2", creature("alice", guard(more)))
    expect([stuck.all("guard").length, stuck.all("off").length]).toEqual([1, 0])
  }
})
