import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/features/drives/store/drivesApi", () => {
  const drivesAPI = { list: vi.fn(), create: vi.fn(), get: vi.fn() }
  return { drivesAPI, default: drivesAPI, newIdempotencyKey: () => "k" }
})
vi.mock("@/features/drives/store/driveSettingsApi", () => ({
  driveSettingsAPI: { runtimeStatus: vi.fn() },
}))

import DrivesWidget from "./DrivesWidget.vue"
import { mountInSession, phoneChat } from "@/features/session/testing/phoneHost"
import { useDrivesStore } from "@/features/drives/store/drives"
import { drivesAPI } from "@/features/drives/store/drivesApi"
import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"

const INSTANCE = {
  id: "g1",
  graph_id: "g1",
  home_node: "box",
  creatures: [
    { creature_id: "c-lead", name: "lead", is_privileged: true },
    { creature_id: "c-worker", name: "worker" },
  ],
}
const drive = (id, extra = {}) => ({
  drive_id: id,
  kind: "generic",
  title: `Drive ${id}`,
  status: "active",
  revision: 1,
  owner: "user:me",
  allowed_actions: [],
  ...extra,
})
const DRIVES = [
  drive("d1", { assignee_creature_id: "c-worker" }),
  drive("d2", { status: "blocked" }),
  drive("d3", { assignee_creature_id: "c-lead", kind: "goal" }),
]
const DriveEditor = {
  name: "DriveEditor",
  template: "<div />",
  props: ["modelValue", "mode", "kinds", "creatures", "defaultCreatureId", "saving"],
  emits: ["update:modelValue", "create"],
}

async function open(mode, { drives = DRIVES, chat = phoneChat() } = {}) {
  drivesAPI.list.mockResolvedValue(drives)
  const mounted = mountInSession(DrivesWidget, {
    props: { mode },
    instance: INSTANCE,
    chat,
    stubs: { DriveEditor },
  })
  await flushPromises()
  return mounted
}
const titles = (wrapper) => wrapper.findAll(".drive-row").map((r) => r.text().match(/Drive d\d/)[0])
const groups = (wrapper) =>
  wrapper
    .findAll("[data-test^='drive-group-']")
    .map((g) => [g.attributes("data-test").slice(12), titles(g)])

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  localStorage.clear()
})

describe("DrivesWidget", () => {
  it("groups the pinned list by creature and filters it; the floating one keeps showing every drive", async () => {
    const { wrapper } = await open("side")
    expect(groups(wrapper)).toEqual([
      ["c-lead", ["Drive d3"]],
      ["c-worker", ["Drive d1"]],
      ["__unassigned", ["Drive d2"]],
    ])

    expect(wrapper.findAll(".drive-row")[1].text()).toContain("→ worker")

    const store = useDrivesStore("g1")
    store.setFilter("assignee", "c-worker")
    await flushPromises()
    expect(titles(wrapper)).toEqual(["Drive d1"])
    store.setFilter("status", ["blocked"])
    await flushPromises()
    expect(titles(wrapper)).toEqual([])
    expect(wrapper.get("[data-test='drives-empty']").text()).toContain("match")
    expect(wrapper.find("[data-test='drive-filters']").exists()).toBe(true)

    const { wrapper: floating } = await open("widget")
    expect(titles(floating)).toEqual(["Drive d1", "Drive d3", "Drive d2"])
    expect(floating.find("[data-test='drive-filters']").exists()).toBe(false)
  })

  it("creates a goal for the creature whose conversation is open, from the kinds its machine runs", async () => {
    driveSettingsAPI.runtimeStatus.mockResolvedValue({
      registrations: [{ kind: "generic" }, { kind: "goal" }, { kind: "generic" }],
    })
    const { wrapper } = await open("widget", {
      drives: [],
      chat: phoneChat({ activeTab: "worker" }),
    })
    await wrapper.get("[data-test='drive-new']").trigger("click")
    await flushPromises()
    const editor = wrapper.getComponent(DriveEditor)
    expect(driveSettingsAPI.runtimeStatus).toHaveBeenCalledWith("box")
    expect(editor.props()).toMatchObject({
      modelValue: true,
      mode: "create",
      kinds: ["goal", "generic"],
      defaultCreatureId: "c-worker",
    })

    drivesAPI.create.mockRejectedValueOnce({ message: "no" })
    const request = { kind: "goal", scope_type: "graph", title: "Ship" }
    editor.vm.$emit("create", request)
    await flushPromises()
    expect(editor.props("modelValue")).toBe(true)

    drivesAPI.create.mockResolvedValueOnce(drive("d9"))
    editor.vm.$emit("create", request)
    await flushPromises()
    expect(drivesAPI.create).toHaveBeenLastCalledWith("g1", { ...request, scope_id: "g1" })
    expect(editor.props("modelValue")).toBe(false)
    expect(titles(wrapper)).toEqual(["Drive d9"])
  })

  it("says that it loads until the drives were read, then that there are none", async () => {
    let answer
    drivesAPI.list.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    const { wrapper } = mountInSession(DrivesWidget, { instance: INSTANCE })
    await flushPromises()
    expect(wrapper.find("[data-test='drives-loading']").text()).toBe("Loading...")
    expect(wrapper.find("[data-test='drives-empty']").exists()).toBe(false)
    answer([])
    await flushPromises()
    expect(wrapper.find("[data-test='drives-loading']").exists()).toBe(false)
    expect(wrapper.find("[data-test='drives-empty']").exists()).toBe(true)
  })
})
