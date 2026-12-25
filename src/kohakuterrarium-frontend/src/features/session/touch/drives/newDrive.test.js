import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/platform/navigation/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))
vi.mock("@/features/drives/store/driveSettingsApi", () => ({
  driveSettingsAPI: { runtimeStatus: vi.fn() },
}))
vi.mock("element-plus", async (original) => ({
  ...(await original()),
  ElMessage: { success: vi.fn(), error: vi.fn() },
}))

import DriveList from "./DriveList.vue"
import NewDrivePage from "./NewDrivePage.vue"
import { creatableKinds, driveRequest, readSpec } from "./newDrive"
import { mountInSession, phoneChat, PHONE_INSTANCE } from "@/features/session/testing/phoneHost"
import { useDrivesStore } from "@/features/drives/store/drives"
import { driveSettingsAPI } from "@/features/drives/store/driveSettingsApi"

const FORM = {
  kind: "goal",
  what: "",
  creatureId: "w1",
  goesOn: false,
  confirm: false,
  criteria: "",
  constraints: "",
  maxTurns: "",
  spec: "{}",
}
const runs = (...kinds) =>
  driveSettingsAPI.runtimeStatus.mockResolvedValue({
    enabled: true,
    registrations: kinds.map((kind) => ({ kind })),
  })

describe("creatableKinds", () => {
  it("names each kind once, goals first, of the machine that hosts the session", async () => {
    runs("generic", "goal", "generic")
    expect(await creatableKinds("node-b")).toEqual(["goal", "generic"])
    expect(driveSettingsAPI.runtimeStatus).toHaveBeenLastCalledWith("node-b")
  })

  it("is empty when drives are switched off, and a goal when the machine does not tell", async () => {
    driveSettingsAPI.runtimeStatus.mockResolvedValue({
      enabled: false,
      registrations: [{ kind: "goal" }],
    })
    expect(await creatableKinds()).toEqual([])
    driveSettingsAPI.runtimeStatus.mockRejectedValue(new Error("403"))
    expect(await creatableKinds()).toEqual(["goal"])
  })
})

describe("driveRequest", () => {
  it("needs what to reach, and for a goal who does it", () => {
    expect(driveRequest({ ...FORM, what: "  " })).toBeNull()
    expect(driveRequest({ ...FORM, what: "Tests", creatureId: "" })).toBeNull()
    const free = driveRequest({ ...FORM, kind: "generic", what: "Tests", creatureId: "" })
    expect(free).toEqual({ kind: "generic", title: "Tests", scope_type: "graph", spec: {} })
  })

  it("fills the spec of a goal", () => {
    const request = driveRequest({
      ...FORM,
      what: " Keep it\nfast ",
      goesOn: true,
      confirm: true,
      criteria: "a\n\n b ",
      maxTurns: 5,
    })
    expect(request).toEqual({
      kind: "goal",
      title: "Keep it fast",
      scope_type: "graph",
      assignee_creature_id: "w1",
      spec: {
        objective: "Keep it\nfast",
        success_criteria: ["a", "b"],
        constraints: [],
        autonomy: "continue_when_ready",
        completion_policy: "user_confirm",
        budgets: { max_turns: 5 },
      },
    })
  })

  it("takes only a JSON object as the spec of another kind", () => {
    expect(readSpec("")).toEqual({})
    expect(readSpec("[1]")).toBeNull()
    expect(driveRequest({ ...FORM, kind: "generic", what: "x", spec: "{" })).toBeNull()
  })
})

describe("a new drive from the list", () => {
  const INSTANCE = {
    ...PHONE_INSTANCE,
    creatures: PHONE_INSTANCE.creatures.map((c, i) => ({ ...c, creature_id: ["w1", "l1"][i] })),
  }
  let store
  const form = () =>
    mountInSession(NewDrivePage, {
      instance: INSTANCE,
      chat: phoneChat({ activeTab: "worker" }),
      props: { payload: { kinds: ["goal", "generic"] } },
    })
  const fill = async (wrapper, text) => {
    await wrapper.find("[data-test='drive-what']").setValue(text)
    await wrapper.find("form").trigger("submit")
    await flushPromises()
  }

  beforeEach(() => {
    setActivePinia(createPinia())
    store = useDrivesStore("g1")
    store.sessionId = "g1"
  })

  it("is offered in an empty list, with the kinds of the machine", async () => {
    runs("goal", "generic")
    const { wrapper, ctx } = mountInSession(DriveList, { instance: INSTANCE })
    await flushPromises()
    await wrapper.find("[data-test='drive-new']").trigger("click")
    expect(ctx.side.value).toEqual({ kind: "newDrive", payload: { kinds: ["goal", "generic"] } })
  })

  it("goes to the creature in view, and the new drive takes the place of the form", async () => {
    store.create = vi.fn(async () => {
      store.order.push("d9")
      return { ok: true }
    })
    const { wrapper, ctx } = form()
    ctx.openSide("newDrive", {})
    expect(wrapper.find("[data-test='drive-create']").element.disabled).toBe(true)
    await fill(wrapper, "Write the limits page")
    expect(store.create.mock.calls[0][0]).toMatchObject({
      kind: "goal",
      scope_id: "g1",
      assignee_creature_id: "w1",
      spec: { objective: "Write the limits page", autonomy: "continue_when_ready" },
    })
    expect(ctx.side.value).toEqual({ kind: "drive", payload: { driveId: "d9" } })
    ctx.closeSide()
    expect(ctx.side.value).toBeNull()
  })

  it("keeps the form when the server refuses", async () => {
    store.create = vi.fn(async () => ({ ok: false, detail: "no" }))
    const { wrapper, ctx } = form()
    ctx.openSide("newDrive", {})
    await fill(wrapper, "Tests")
    expect(wrapper.find("[data-test='drive-what']").element.value).toBe("Tests")
    expect(ctx.side.value.kind).toBe("newDrive")
  })

  it("says so where drives are switched off", async () => {
    runs()
    const { wrapper } = mountInSession(DriveList, { instance: INSTANCE })
    await flushPromises()
    expect(wrapper.find("[data-test='drive-new']").exists()).toBe(false)
    expect(wrapper.find("[data-test='drives-off']").exists()).toBe(true)
  })
})
