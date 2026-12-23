import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

const { state } = vi.hoisted(() => ({ state: {} }))
vi.mock("@/platform/pageVersion/pageVersion", async () => {
  const { ref } = await import("vue")
  state.notice = ref(false)
  state.old = ref(false)
  return { updateNotice: state.notice, pageIsOld: state.old, dismissUpdate: vi.fn() }
})
vi.mock("@/platform/pageVersion/unsavedWork", () => ({
  noteSaved: (response) => response,
  unsavedKinds: vi.fn(() => []),
  reloadAnyway: vi.fn(),
}))

import LoadingPart from "@/platform/pageVersion/LoadingPart.vue"
import MissingPart from "@/platform/pageVersion/MissingPart.vue"
import UpdateBar from "./UpdateBar.vue"
import { dismissUpdate } from "@/platform/pageVersion/pageVersion"
import { reloadAnyway, unsavedKinds } from "@/platform/pageVersion/unsavedWork"

const HEIGHT = "--kt-top-bar"
const press = (w, name) => w.get(`[data-test="${name}"]`).trigger("click")

let w
beforeEach(() => {
  setActivePinia(createPinia())
  vi.clearAllMocks()
  unsavedKinds.mockReturnValue([])
  state.notice.value = true
  state.old.value = true
  vi.spyOn(HTMLElement.prototype, "offsetHeight", "get").mockReturnValue(34)
})
afterEach(() => {
  w?.unmount()
  vi.restoreAllMocks()
})

describe("the update bar", () => {
  it("shows only while there is something to tell, and frees its height", async () => {
    state.notice.value = false
    w = mount(UpdateBar)
    expect(w.find("[data-test='update-bar']").exists()).toBe(false)
    state.notice.value = true
    await nextTick()
    expect(w.text()).toContain("KT was updated")
    expect(document.documentElement.style.getPropertyValue(HEIGHT)).toBe("34px")
    state.notice.value = false
    await nextTick()
    expect(document.documentElement.style.getPropertyValue(HEIGHT)).toBe("")
  })

  it("reloads at once when nothing is lost, and never by itself", async () => {
    w = mount(UpdateBar)
    expect(reloadAnyway).not.toHaveBeenCalled()
    await press(w, "update-reload")
    expect(reloadAnyway).toHaveBeenCalledTimes(1)
  })

  it("names what is lost and reloads only when asked again", async () => {
    unsavedKinds.mockReturnValue(["attachments", "form"])
    w = mount(UpdateBar)
    await press(w, "update-reload")
    expect(reloadAnyway).not.toHaveBeenCalled()
    expect(w.text()).toContain("attachments, text in a form")
    await press(w, "update-later")
    expect(w.text()).toContain("KT was updated")
    expect(dismissUpdate).not.toHaveBeenCalled()
    await press(w, "update-reload")
    await press(w, "update-reload")
    expect(reloadAnyway).toHaveBeenCalledTimes(1)
  })

  it("Later puts it away", async () => {
    w = mount(UpdateBar)
    await press(w, "update-later")
    expect(dismissUpdate).toHaveBeenCalledTimes(1)
  })
})

describe("a part that could not load", () => {
  it("says whether the new version is needed", async () => {
    w = mount(MissingPart)
    expect(w.text()).toContain("This part needs the new version")
    state.old.value = false
    await nextTick()
    expect(w.text()).toContain("This part could not be loaded")
  })

  it("asks before work is lost", async () => {
    unsavedKinds.mockReturnValue(["files"])
    w = mount(MissingPart)
    await press(w, "missing-part-reload")
    expect(reloadAnyway).not.toHaveBeenCalled()
    expect(w.text()).toContain("changed files")
    await press(w, "missing-part-reload")
    expect(reloadAnyway).toHaveBeenCalledTimes(1)
  })

  it("needs no store, as a chart outside the app has none", async () => {
    setActivePinia(undefined)
    w = mount(LoadingPart)
    expect(w.attributes("aria-label")).toMatch(/^Loading/)
    w.unmount()
    unsavedKinds.mockReturnValue(["files"])
    w = mount(MissingPart)
    await press(w, "missing-part-reload")
    expect(w.text()).toContain("changed files")
  })
})
