import { flushPromises, mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"

const streams = vi.hoisted(() => [])
vi.mock("@/utils/appUpdateApi", async (original) => {
  const real = await original()
  const quiet = Object.fromEntries(
    Object.keys(real.appUpdateAPI).map((name) => [name, vi.fn(async () => ({}))]),
  )
  const openProgressStream = (handlers) => {
    streams.push(handlers)
    return { close: () => queueMicrotask(handlers.onClose) }
  }
  return { ...real, appUpdateAPI: { ...quiet, openProgressStream } }
})

import { useAppUpdate } from "@/composables/useAppUpdate"

describe("the progress of an update", () => {
  let wrapper
  let update
  beforeEach(async () => {
    streams.length = 0
    const Host = { setup: () => ((update = useAppUpdate()), () => null) }
    wrapper = mount(Host, { global: { plugins: [createPinia()] } })
    await flushPromises()
    await update.startUpdate()
  })
  afterEach(() => wrapper.unmount())

  it("has ended when the connection is lost, and says so", () => {
    expect(update.progress).toMatchObject({ open: true, status: null })
    streams[0].onClose()
    expect(update.progress).toMatchObject({ open: true, status: "lost" })
    expect(update.progress.message).toBeTruthy()
  })

  it("keeps its result when the connection closes after it", () => {
    streams[0].onFrame({ status: "ok", message: "done" })
    streams[0].onClose()
    expect(update.progress).toMatchObject({ status: "ok", message: "done" })
  })

  it("is not ended by the connection of the update before", async () => {
    update.closeProgress()
    await update.startUpdate()
    await flushPromises()
    expect(update.progress).toMatchObject({ open: true, status: null })
  })
})
