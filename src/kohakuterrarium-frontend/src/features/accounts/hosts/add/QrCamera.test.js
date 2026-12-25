import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"

import QrCamera from "@/features/accounts/hosts/add/QrCamera.vue"

const stop = vi.fn()
let codes

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  codes = []
  stop.mockClear()
  vi.stubGlobal(
    "BarcodeDetector",
    class {
      detect = async () => codes
    },
  )
  vi.spyOn(HTMLMediaElement.prototype, "play").mockResolvedValue()
  camera(async () => ({ getTracks: () => [{ stop }] }))
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

function camera(getUserMedia) {
  Object.defineProperty(navigator, "mediaDevices", { configurable: true, value: { getUserMedia } })
}

it("looks until it sees a code, then lets go of the camera", async () => {
  const page = mount(QrCamera)
  // The reader comes with a part of its own.
  await vi.dynamicImportSettled()
  await flushPromises()
  expect(page.emitted("found")).toBeUndefined()
  codes = [{ rawValue: "ktconnect://a:1/?token=t" }]
  await vi.advanceTimersByTimeAsync(300)
  expect(page.emitted("found")).toEqual([["ktconnect://a:1/?token=t"]])
  page.unmount()
  expect(stop).toHaveBeenCalledOnce()
})

it("says that it failed when the camera is refused", async () => {
  camera(async () => {
    throw new Error("NotAllowedError")
  })
  const page = mount(QrCamera)
  await flushPromises()
  expect(page.emitted("failed")).toHaveLength(1)
})

it("lets go of a camera that opens after it was closed", async () => {
  let open
  camera(() => new Promise((resolve) => (open = resolve)))
  const page = mount(QrCamera)
  page.unmount()
  open({ getTracks: () => [{ stop }] })
  await flushPromises()
  expect(stop).toHaveBeenCalledOnce()
})
