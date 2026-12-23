import { flushPromises, mount } from "@vue/test-utils"
import { ElDialog } from "element-plus"
import { createPinia } from "pinia"
import { afterEach, beforeEach, expect, it, vi } from "vitest"
import { reactive } from "vue"

const update = vi.hoisted(() => ({}))
vi.mock("@/composables/useAppUpdate", () => ({ useAppUpdate: () => update }))
vi.mock("@/utils/api", () => ({
  default: { get: vi.fn(async () => ({ data: {} })) },
  configAPI: { getDiagnostics: vi.fn(async () => ({})) },
}))

import "@/nav/dialogBack"
import { _resetShellKindForTests, useShellKind } from "@/composables/useShellKind"
import { _resetTouchHistoryForTests } from "@/nav/touchHistory"
import SoftwareSection from "./SoftwareSection.vue"

const wait = (ms = 80) => new Promise((resolve) => setTimeout(resolve, ms))
const escape = () =>
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape", code: "Escape" }))
const shown = () => {
  const overlay = document.querySelector(".el-dialog")?.closest(".el-overlay")
  return Boolean(overlay) && overlay.style.display !== "none"
}

let wrapper
beforeEach(async () => {
  useShellKind().setOverride("compact")
  const progress = reactive({
    open: true,
    phase: "Installing",
    percent: 40,
    message: "",
    status: "",
  })
  Object.assign(update, {
    progress,
    error: { value: "" },
    closeProgress: vi.fn(() => (progress.open = false)),
  })
  wrapper = mount(SoftwareSection, {
    attachTo: document.body,
    global: {
      plugins: [createPinia()],
      components: { ElDialog },
      stubs: {
        transition: false,
        VersionCard: true,
        UpdateSettingsGroup: true,
        AdvancedUpdateGroup: true,
        DetailsGroup: true,
      },
    },
  })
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

it("keeps showing a running update, whatever is pressed", async () => {
  escape()
  window.history.back()
  await wait(400)
  expect(document.querySelectorAll(".el-dialog button")).toHaveLength(0)
  expect(update.closeProgress).not.toHaveBeenCalled()
  expect(shown()).toBe(true)
})

it.each([
  ["Escape", escape],
  ["Back", () => window.history.back()],
  ["its close button", () => document.querySelector(".el-dialog__headerbtn").click()],
])("can be left by %s once the update has ended", async (_name, leave) => {
  update.progress.status = "ok"
  await wait()
  leave()
  await wait(400)
  expect(update.closeProgress).toHaveBeenCalled()
  expect(shown()).toBe(false)
})
