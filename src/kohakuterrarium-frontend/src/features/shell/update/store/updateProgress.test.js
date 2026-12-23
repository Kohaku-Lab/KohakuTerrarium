import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"

import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"

describe("the progress of an update", () => {
  let progress
  let stream
  beforeEach(() => {
    setActivePinia(createPinia())
    progress = useUpdateProgressStore()
    progress.follow((handlers) => (stream = handlers))
  })

  it("goes on in the background and shows itself again with the result", () => {
    expect(progress).toMatchObject({ open: true, running: true })
    progress.open = false
    stream.onFrame({ phase: "Downloading", percent: 41.6, message: "x" })
    expect(progress).toMatchObject({ open: false, running: true, percent: 42 })

    stream.onFrame({ phase: "failed", percent: 100, message: "no space", status: "failed" })
    expect(progress).toMatchObject({ open: true, running: false, message: "no space" })

    progress.open = false
    stream.onClose()
    expect(progress).toMatchObject({ open: false, status: "failed" })
  })

  it("shows itself again when its connection is lost", () => {
    progress.open = false
    stream.onClose()
    expect(progress).toMatchObject({ open: true, status: "lost" })
  })

  it("does not start another one beside it, and starts afresh after it", () => {
    const connect = vi.fn()
    progress.follow(connect)
    expect(connect).not.toHaveBeenCalled()

    stream.onFrame({ percent: 100, status: "ok", "restart-required": true })
    expect(progress.restartRequired).toBe(true)
    progress.follow(connect)
    expect(connect).toHaveBeenCalledOnce()
    expect(progress).toMatchObject({ running: true, percent: 0, restartRequired: false })
  })
})
