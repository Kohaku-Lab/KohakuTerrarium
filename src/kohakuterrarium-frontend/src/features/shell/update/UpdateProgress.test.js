import { flushPromises, mount } from "@vue/test-utils"
import { ElDialog, ElProgress } from "element-plus"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { h } from "vue"

import "@/platform/navigation/dialogBack"
import UpdateLine from "@/features/shell/update/UpdateLine.vue"
import UpdateProgress from "@/features/shell/update/UpdateProgress.vue"
import { _resetShellKindForTests, useShellKind } from "@/platform/device/useShellKind"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"

let runs = "3.0.0"
vi.mock("@/platform/api/api", async (original) => {
  const api = await original()
  return {
    ...api,
    configAPI: { ...api.configAPI, getDiagnostics: async () => ({ version: runs }) },
  }
})

const wait = (ms = 80) => new Promise((resolve) => setTimeout(resolve, ms))
const shown = () => {
  const overlay = document.querySelector(".el-dialog")?.closest(".el-overlay")
  return Boolean(overlay) && overlay.style.display !== "none"
}
const line = () => wrapper.find("[data-test='update-line']")
const leaveButton = () => document.querySelector("[data-test='update-leave']")

let wrapper
let progress
let stream
beforeEach(async () => {
  useShellKind().setOverride("compact")
  const pinia = createPinia()
  setActivePinia(pinia)
  progress = useUpdateProgressStore()
  wrapper = mount(
    { render: () => [h(UpdateProgress), h(UpdateLine)] },
    {
      attachTo: document.body,
      global: {
        plugins: [pinia],
        components: { ElDialog, ElProgress },
        stubs: { transition: false },
      },
    },
  )
  expect(line().exists()).toBe(false)
  progress.follow((handlers) => (stream = handlers))
  await vi.dynamicImportSettled()
  await flushPromises()
  await wait()
})

afterEach(() => {
  wrapper.unmount()
  _resetTouchHistoryForTests()
  _resetShellKindForTests()
  window.localStorage.clear()
  document.body.innerHTML = ""
})

it.each([
  ["its button", () => leaveButton().click()],
  [
    "Escape",
    () => document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape" })),
  ],
  ["Back", () => window.history.back()],
])("left by %s, an update goes on as a line and opens again when it failed", async (_n, leave) => {
  expect(shown()).toBe(true)
  expect(leaveButton().textContent).toContain("Continue in background")
  leave()
  await wait(400)
  expect(shown()).toBe(false)
  stream.onFrame({ percent: 40 })
  await wait()
  expect(line().text()).toContain("40%")

  await line().trigger("click")
  await wait(400)
  expect(shown()).toBe(true)
  leave()
  await wait(400)

  stream.onFrame({ phase: "failed", percent: 100, message: "no space", status: "failed" })
  await wait(400)
  expect(shown()).toBe(true)
  expect(line().exists()).toBe(false)
  expect(document.querySelector("[data-test='update-message']").textContent).toBe("no space")
  expect(leaveButton().textContent).toContain("Close")
})

it("the finished window goes once the new version runs, and not for a lost line", async () => {
  stream.onFrame({ phase: "done", status: "ok", version: "3.0.1", "restart-required": true })
  await wait()
  window.dispatchEvent(new Event("kt:server-back"))
  await wait(400)
  expect(shown()).toBe(true)
  runs = "3.0.1"
  window.dispatchEvent(new Event("kt:server-back"))
  await wait(400)
  expect(shown()).toBe(false)
})

it("each part of an update is named in the language of the page, not by the launcher's own word", async () => {
  const heading = () => document.querySelector(".el-dialog__title").textContent
  const detail = () => document.querySelector("[data-test='update-message']").textContent
  const parts = ["resolve", "download", "extract", "smoke", "done"]
  for (const phase of parts) {
    stream.onFrame({
      phase,
      percent: 50,
      message: phase === "download" ? "raw 3.0.1: 70 / 140 MB" : `raw ${phase}`,
    })
    await wait(0)
    expect(heading().toLowerCase()).not.toBe(phase)
    expect(heading()).not.toContain("software.")
    expect(detail()).toBe(phase === "download" ? "70 / 140 MB" : "")
  }
})
