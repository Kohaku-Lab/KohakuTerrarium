import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { ref } from "vue"

vi.mock("@/features/drives/store/drivesApi", () => ({ drivesAPI: { list: vi.fn() } }))

import { drivesAPI } from "@/features/drives/store/drivesApi"
import { useSessionDrives } from "./useSessionDrives.js"

let page
beforeEach(() => {
  setActivePinia(createPinia())
  drivesAPI.list.mockReset().mockResolvedValue({ drives: [] })
})
afterEach(() => page.unmount())

/** A page that keeps the drives of `session` current. */
function open(session) {
  const ctx = { sessionId: ref(session), instanceId: ref(session) }
  const setup = () => (useSessionDrives(ctx, { poll: true }), () => null)
  page = mount({ setup })
}

it("asks for the drives of a session once when it opens, and again when it is opened again", async () => {
  open("g1")
  await flushPromises()
  expect(drivesAPI.list).toHaveBeenCalledOnce()
  page.unmount()
  open("g1")
  await flushPromises()
  expect(drivesAPI.list).toHaveBeenCalledTimes(2)
})
