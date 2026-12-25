import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import ConnectPanel from "@/features/connect/ConnectPanel.vue"
import { programsAPI } from "@/features/connect/programsApi"
import { guestsAPI } from "@/features/symbionts/guests/guestsApi"
import { useInstancesStore } from "@/state/sessions/instances"
import { symbiontsAPI } from "@/features/symbionts/api"
import { addApi } from "@/state/sessions/adding/runAddPlan"
import { configAPI } from "@/platform/api/api"
import { useTabsStore } from "@/state/tabs/tabs"

vi.mock("@/features/connect/programsApi", () => ({
  programsAPI: { list: vi.fn(), prepare: vi.fn() },
}))
vi.mock("@/features/symbionts/api", () => ({
  symbiontsAPI: { list: vi.fn(async () => ({ symbionts: [], invitations: [] })), invite: vi.fn() },
}))
vi.mock("@/features/symbionts/guests/guestsApi", async (original) => ({
  ...(await original()),
  guestsAPI: { list: vi.fn(async () => ({ guests: [], invitations: [] })), invite: vi.fn() },
}))

const SESSION = {
  id: "g1",
  config_name: "Harbour",
  status: "running",
  home_node: "_host",
  creatures: [{ name: "claude-code", creature_id: "c1" }],
  channels: [],
}
const row = (id, more = {}) => ({
  id,
  name: id,
  detail: "ready",
  about: "",
  usable: true,
  asks_sign_in: false,
  installs: false,
  package: "",
  ...more,
})
const PREPARED = {
  creature: "@kt-biome/creatures/general",
  models: [
    { id: "claude-code/opus", name: "opus" },
    { id: "claude-code/haiku", name: "haiku" },
  ],
  model: "claude-code/opus",
}

let wrapper
const part = (id) => wrapper.find(`[data-test="${id}"]`)

async function open(props = {}) {
  wrapper = mount(ConnectPanel, { props, global: { stubs: { CodexLoginModal: true } } })
  await flushPromises()
}

async function pick(program) {
  await part(`program-${program}`).find("button").trigger("click")
}

beforeEach(() => {
  setActivePinia(createPinia())
  const instances = useInstancesStore()
  instances.list = [SESSION]
  vi.spyOn(instances, "fetchAll").mockResolvedValue()
  vi.spyOn(configAPI, "getServerInfo").mockResolvedValue({ cwd: "/work/tea" })
  programsAPI.list
    .mockReset()
    .mockResolvedValue([row("claude-code"), row("codex", { asks_sign_in: true }), row("agy")])
  programsAPI.prepare.mockReset().mockResolvedValue(PREPARED)
})
afterEach(() => {
  wrapper.unmount()
  vi.restoreAllMocks()
})

it("adds a program to the session with the chosen model, under a name that is free", async () => {
  const add = vi.spyOn(addApi, "addCreature").mockResolvedValue({ creature_id: "c2" })
  const channels = vi.spyOn(addApi, "addChannel").mockResolvedValue({})
  const wired = vi.spyOn(addApi, "wire").mockResolvedValue({})
  await open({ sessionId: "g1", start: "creature" })
  await pick("claude-code")
  await part("program-use").trigger("click")
  await flushPromises()
  expect(part("program-name").element.value).toBe("claude-code-2")
  await part("program-model").setValue("claude-code/haiku")
  await part("program-add").trigger("submit")
  await flushPromises()
  expect(add.mock.calls[0]).toEqual([
    "g1",
    expect.objectContaining({
      config_path: PREPARED.creature,
      llm: "claude-code/haiku",
      name: "claude-code-2",
    }),
  ])
  // The session had no channel, so they get one to talk in.
  expect(channels.mock.calls.map(([, name]) => name)).toEqual(["team"])
  expect(new Set(wired.mock.calls.map(([, who]) => who))).toEqual(new Set(["c2", "claude-code"]))
  expect(wrapper.emitted("added")).toEqual([[{ name: "claude-code-2" }]])
})

it("shows what the user has to do first, and tries again", async () => {
  const [title, cause] = [{ text: "Not signed in" }, { text: "Sign in once." }]
  const problem = { id: "no_sign_in", title, cause, actions: [] }
  programsAPI.prepare.mockResolvedValueOnce({ problem })
  await open({ sessionId: "g1", start: "creature" })
  await pick("agy")
  await part("program-use").trigger("click")
  await flushPromises()
  expect(part("program-agy").text()).toContain("Not signed in")
  expect(part("program-add").exists()).toBe(false)
  wrapper.findComponent({ name: "ProblemCard" }).vm.$emit("act", "retry")
  await flushPromises()
  expect(part("program-add").exists()).toBe(true)
})

it("leads from Codex to its sign-in, and to its own window", async () => {
  await open({ sessionId: "g1", start: "creature" })
  await pick("codex")
  await part("program-sign-in").trigger("click")
  expect(wrapper.findComponent({ name: "CodexLoginModal" }).props("open")).toBe(true)
  await part("program-itself").trigger("click")
  expect(part("invite-create").exists()).toBe(true)
  expect(part("connect-session").element.checked).toBe(true)
})

it("opens with the program that was offered, once", async () => {
  await open({ sessionId: "g1", start: "creature", program: "claude-code" })
  expect(part("program-claude-code").find('[data-test="program-use"]').exists()).toBe(true)
  await pick("claude-code")
  expect(part("program-use").exists()).toBe(false)
})

it("leads from a phone to the KT of a computer", async () => {
  const far = row("agy", { usable: false, elsewhere: true, how: "On the computer", command: "" })
  programsAPI.list.mockResolvedValue([far])
  const asked = vi.fn()
  window.addEventListener("kt-open-host-picker", asked, { once: true })
  await open({ start: "creature", program: "agy" })
  expect(part("program-agy").text()).toContain("On the computer")
  await part("program-elsewhere").trigger("click")
  expect(asked).toHaveBeenCalledOnce()
})

it("asks which session it is about where there is none, and invites into that one", async () => {
  guestsAPI.invite.mockResolvedValue({ guest_id: "i1", text: "kt-link join", expires_at: 1 })
  await open()
  expect(part("invite-create").exists()).toBe(false)
  await part("connect-session").setValue()
  expect(part("connect-session-choice").element.value).toBe("g1")
  await flushPromises()
  await part("invite-create").trigger("click")
  expect(guestsAPI.invite.mock.calls[0][0]).toBe("g1")
  wrapper.findComponent({ name: "InvitePanel" }).vm.$emit("talk", { name: "claude" })
  const tabs = useTabsStore()
  expect(tabs.byId["attach:g1"].initialTab).toBe("claude")
  expect(tabs.takeWantedChat("g1").conversation).toBe("claude")
  expect(wrapper.emitted("opened")).toHaveLength(1)
  await part("connect-manage").setValue()
  expect(part("connect-session-choice").exists()).toBe(false)
  await part("invite-create").trigger("click")
  expect(symbiontsAPI.invite).toHaveBeenCalledOnce()
})
