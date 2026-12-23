import { mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest"

import { _resetShellKindForTests, useShellKind } from "@/platform/device/useShellKind"
import { _resetTouchHistoryForTests } from "@/platform/navigation/touchHistory"
import "@/platform/navigation/dialogBack"
import { ElementDialog } from "@/design/dialog/laterDialogs"
import { loadView } from "@/platform/pageVersion/lazyView"
import { resumeWithImageChoices } from "@/features/shell/resume/resumeImages"
import { prepareWorkspaceResume } from "@/features/shell/newSession/workdirPrompt"

const preflightResume = vi.hoisted(() => vi.fn())
vi.mock("@/platform/api/api", () => ({
  default: { get: vi.fn(async () => ({ data: {} })) },
  sessionAPI: { preflightResume },
  filesAPI: { browseDirectories: vi.fn(async () => ({ directories: [], roots: [] })) },
}))

import ResumeImagesDialog from "./ResumeImagesDialog.vue"
import WorkspaceResumeDialog from "./WorkspaceResumeDialog.vue"

const wait = (ms = 60) => new Promise((resolve) => setTimeout(resolve, ms))
const click = (selector) => () => document.querySelector(selector).click()
const WAYS_OUT = [
  ["its close button", click(".el-dialog__headerbtn")],
  ["Back", () => window.history.back()],
]

beforeAll(() => loadView(ElementDialog))

let wrapper
function show(component) {
  wrapper = mount(component, {
    attachTo: document.body,
    global: { plugins: [createPinia()], stubs: { transition: false } },
  })
}

beforeEach(() => {
  _resetShellKindForTests()
  useShellKind().setOverride("compact")
  preflightResume.mockReset()
})

afterEach(() => {
  wrapper.unmount()
  _resetTouchHistoryForTests()
  _resetShellKindForTests()
  window.localStorage.clear()
  window.history.replaceState(null, "")
  document.body.innerHTML = ""
})

describe.each(WAYS_OUT)("leaving a resume by %s", (_name, leave) => {
  it("resumes nothing when pictures are missing, and asks again the next time", async () => {
    show(ResumeImagesDialog)
    const detail = { code: "missing_resume_images", examples: [], total: 1, repairable: 1 }
    const resume = vi.fn(async () => {
      throw Object.assign(new Error("409"), { response: { data: { detail } } })
    })
    for (let times = 1; times <= 2; times += 1) {
      const answer = resumeWithImageChoices(resume)
      await wait()
      leave()
      expect(await answer).toBeNull()
      expect(resume).toHaveBeenCalledTimes(times)
      await wait(400)
    }
  })

  it("resumes nothing when the folder is missing, and asks again the next time", async () => {
    show(WorkspaceResumeDialog)
    preflightResume.mockResolvedValue({ ready: false, gaps: [{ gap_id: "g", path: "/gone" }] })
    for (let times = 1; times <= 2; times += 1) {
      const answer = prepareWorkspaceResume("saved")
      await wait()
      expect(document.body.textContent).toContain("/gone")
      leave()
      expect((await answer).action).toBe("cancel")
      expect(preflightResume).toHaveBeenCalledTimes(times)
      await wait(400)
    }
  })
})
