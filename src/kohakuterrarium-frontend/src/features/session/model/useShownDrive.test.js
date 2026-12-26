/** The two views of one drive follow what the server does with it, also after its end. */

import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const server = vi.hoisted(() => ({ drive: {}, deliveries: [], progress: [] }))
vi.mock(
  "@/platform/ws/serverChanges/feed",
  () => import("@/platform/ws/serverChanges/testing/news"),
)
vi.mock("@/features/drives/store/drivesApi", () => ({
  drivesAPI: {
    list: async () => [{ ...server.drive }],
    get: async () => ({ ...server.drive }),
    deliveries: async () => [...server.deliveries],
    progress: async () => [...server.progress],
    audit: async () => [],
  },
}))

import DriveDetailSide from "@/features/session/side/DriveDetailSide.vue"
import DrivePage from "@/features/session/touch/drives/DrivePage.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"
import { tellChanged } from "@/platform/ws/serverChanges/testing/news"

const DriveDetail = { name: "DriveDetail", template: "<div />", props: ["deliveries", "detail"] }

beforeEach(() => {
  setActivePinia(createPinia())
  server.drive = { drive_id: "d1", title: "Ship it", status: "active", revision: 1 }
  server.deliveries = [{ delivery_id: "t1", state: "pending" }]
  server.progress = []
})

it.each([
  ["beside the chat", DriveDetailSide],
  ["on a phone", DrivePage],
])("the view %s shows a turn that is taken back after the drive ended", async (_, view) => {
  const { wrapper } = mountInSession(view, {
    props: { payload: { driveId: "d1" } },
    stubs: { DriveDetail },
  })
  await flushPromises()
  if (view === DrivePage) await wrapper.find("[data-test='drive-details']").trigger("click")
  const shown = () => {
    const { deliveries, detail } = wrapper.getComponent(DriveDetail).props()
    return [deliveries.map((one) => one.state), detail.progress.map((one) => one.summary)]
  }
  expect(shown()).toEqual([["pending"], []])

  // A creature notes a step: the drive itself stays as it is.
  server.progress = [{ progress_id: "p1", summary: "half way" }]
  tellChanged("drive:g1/d1")
  await flushPromises()
  expect(shown()).toEqual([["pending"], ["half way"]])

  // The end comes with the list of drives, what it does to the turn a moment later.
  server.drive = { ...server.drive, status: "completed", revision: 2 }
  tellChanged("drive:g1/d1")
  await flushPromises()
  expect(shown()[0]).toEqual(["pending"])
  server.deliveries = [{ delivery_id: "t1", state: "superseded" }]
  tellChanged("drive:g1/d1")
  await flushPromises()
  expect(shown()[0]).toEqual(["superseded"])
  wrapper.unmount()
})
