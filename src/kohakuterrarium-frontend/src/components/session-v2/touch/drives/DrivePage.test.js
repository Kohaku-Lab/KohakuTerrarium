import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

vi.mock("@/composables/useOpeningTap", () => ({ useOpeningTap: () => () => {} }))

import DriveList from "./DriveList.vue"
import DrivePage from "./DrivePage.vue"
import { assigneeName, driveSteps, driveTroubles } from "./driveModel"
import { mountInSession, PHONE_INSTANCE } from "@/components/session-v2/phone/phoneHost"
import { useDrivesStore } from "@/stores/drives"

const ALL = [
  "transition",
  "assign",
  "unassign",
  "report_progress",
  "propose_terminal",
  "verify_terminal",
  "transfer_owner",
]
const drive = (extra = {}) => ({
  drive_id: "d1",
  title: "Keep it fast",
  kind: "goal",
  status: "active",
  owner: "user:me",
  assignee_creature_id: "w1",
  allowed_actions: ALL,
  ...extra,
})
const INSTANCE = {
  ...PHONE_INSTANCE,
  creatures: PHONE_INSTANCE.creatures.map((c, i) => ({ ...c, creature_id: ["w1", "l1"][i] })),
}
const ids = (record, proposal) => driveSteps(record, proposal).map((step) => step.id)

describe("driveSteps", () => {
  it("offers only what the server would accept from where the drive stands", () => {
    expect(ids(drive())).toEqual([
      "pause",
      "finish",
      "assign",
      "unassign",
      "owner",
      "block",
      "cancel",
    ])
    expect(ids(drive({ status: "waiting" }))).toEqual([
      "wake",
      "pause",
      "assign",
      "unassign",
      "owner",
      "block",
      "cancel",
    ])
    expect(ids(drive({ status: "paused", assignee_creature_id: null }))).toEqual([
      "resume",
      "assign",
      "owner",
      "block",
      "cancel",
    ])
    expect(ids(drive({ status: "draft" }))).not.toContain("pause")
    expect(ids(drive({ status: "completed" }))).toEqual([])
    expect(ids(drive({ allowed_actions: [] }))).toEqual([])
  })

  it("asks to judge a proposed end instead of proposing another", () => {
    expect(ids(drive(), "p1").slice(0, 2)).toEqual(["approve", "reject"])
    expect(ids(drive(), "p1")).not.toContain("finish")
  })
})

it("names the creature that has a drive and what is wrong with it", () => {
  expect(assigneeName(drive(), INSTANCE.creatures)).toBe("worker")
  expect(assigneeName(drive({ assignee_creature_id: "gone" }), INSTANCE.creatures)).toBe("gone")
  expect(
    driveTroubles(drive({ assignment_state: "orphaned", availability: "registration_disabled" }), {
      deadLetter: true,
      retrying: true,
    }),
  ).toHaveLength(3)
  expect(driveTroubles(drive({ availability: "available" }))).toEqual([])
})

describe("the drive screens", () => {
  let store
  beforeEach(() => {
    setActivePinia(createPinia())
    store = useDrivesStore("g1")
    store.sessionId = "g1"
    store.records = { d1: drive() }
    store.order = ["d1"]
    store.select = vi.fn((id) => (store.selectedId = id))
    store.transition = vi.fn().mockResolvedValue({ ok: true })
    store.assign = vi.fn().mockResolvedValue({ ok: true })
    store.reportProgress = vi.fn().mockResolvedValue({ ok: true })
  })
  const tap = (wrapper, name) => wrapper.find(`[data-test='${name}']`).trigger("click")

  it("lists a drive with its creature by name and opens it", async () => {
    const { wrapper, ctx } = mountInSession(DriveList, { instance: INSTANCE })
    expect(wrapper.text()).toContain("worker")
    expect(wrapper.text()).not.toContain("w1")
    await tap(wrapper, "drive-d1")
    expect(ctx.side.value).toEqual({ kind: "drive", payload: { driveId: "d1" } })
  })

  it("gives the drive to a creature picked by name and notes progress", async () => {
    const { wrapper } = mountInSession(DrivePage, {
      props: { payload: { driveId: "d1" } },
      instance: INSTANCE,
    })
    await flushPromises()
    await tap(wrapper, "drive-step-assign")
    await tap(wrapper, "drive-assign-lead")
    expect(store.assign).toHaveBeenCalledWith("d1", "l1")
    await wrapper.find("[data-test='drive-note']").setValue(" half way ")
    await wrapper.find("form").trigger("submit")
    await flushPromises()
    expect(store.reportProgress).toHaveBeenCalledWith("d1", "half way")
    expect(wrapper.find("[data-test='drive-note']").element.value).toBe("")
  })

  it("cancels only at the second tap, and another step takes the first one back", async () => {
    const { wrapper } = mountInSession(DrivePage, {
      props: { payload: { driveId: "d1" } },
      instance: INSTANCE,
    })
    await flushPromises()
    await tap(wrapper, "drive-step-cancel")
    await tap(wrapper, "drive-step-pause")
    await tap(wrapper, "drive-step-cancel")
    expect(store.transition.mock.calls.map((c) => c[1])).toEqual(["paused"])
    await tap(wrapper, "drive-step-cancel")
    expect(store.transition.mock.calls.map((c) => c[1])).toEqual(["paused", "cancelled"])
  })
})
