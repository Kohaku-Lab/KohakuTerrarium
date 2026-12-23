import { createPinia, setActivePinia } from "pinia"
import { shallowMount } from "@vue/test-utils"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick, reactive, ref, shallowRef } from "vue"

import { FILE_DROP_EVENT } from "@/platform/desktop/useDesktopFileDrop"

const state = vi.hoisted(() => ({ ctx: null, composer: null, viewport: null }))
vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => state.ctx }))
vi.mock("@/features/session/chat/useComposerSend", () => ({
  useComposerSend: () => state.composer,
}))
vi.mock("@/features/session/chat/useTranscriptViewport", () => ({
  useTranscriptViewport: () => state.viewport,
}))
vi.mock("@/features/session/chat/useBottomFootprint", () => ({
  useBottomFootprint: () => ({}),
}))
vi.mock("@/features/session/model/v2Strings", () => ({ useV2T: () => (key) => key }))
vi.mock("@/platform/i18n/i18n", () => ({ useI18n: () => ({ t: (key) => key }) }))

import ChatColumn from "./ChatColumn.vue"

let wrapper
let box
function shellDrop(detail) {
  window.dispatchEvent(new CustomEvent(FILE_DROP_EVENT, { detail: { x: 20, y: 20, ...detail } }))
}
beforeEach(() => {
  setActivePinia(createPinia())
  Object.defineProperty(window, "devicePixelRatio", { configurable: true, value: 1 })
  box = { selectionStart: 4, selectionEnd: 7, focus: vi.fn(), setSelectionRange: vi.fn() }
  state.composer = {
    inputText: ref("see OLD here"),
    composerEl: ref({ textarea: box, addFiles: vi.fn() }),
    onInputChanged: vi.fn(),
    sideConversation: {},
  }
  state.ctx = {
    chat: reactive({
      activeTab: "alice",
      _instanceId: "session",
      _historyLoaded: true,
      ensureVisibleHistory: vi.fn(),
      runningJobCountForTab: () => 0,
    }),
    instance: ref({ id: "session" }),
    focused: ref(true),
    column: { actions: shallowRef(null), attachments: ref([]), scrollPositions: new Map() },
  }
  state.viewport = {
    viewportEl: ref(null),
    messages: ref([]),
    processing: ref(false),
    detach: vi.fn(),
    earlierState: ref(""),
  }
  wrapper = shallowMount(ChatColumn)
  vi.spyOn(wrapper.element, "getBoundingClientRect").mockReturnValue({
    left: 0,
    top: 0,
    right: 100,
    bottom: 100,
  })
})
afterEach(() => {
  wrapper?.unmount()
  vi.restoreAllMocks()
})

describe("ChatColumn desktop file drops", () => {
  it("replaces the draft selection, marks an input edit, and restores the caret", async () => {
    shellDrop({ phase: "drop", paths: ["/a", "/b"] })
    expect(state.composer.inputText.value).toBe("see \n`/a`\n`/b`\n here")
    expect(state.composer.onInputChanged).toHaveBeenCalledOnce()
    await nextTick()
    expect(box.focus).toHaveBeenCalledOnce()
    expect(box.setSelectionRange).toHaveBeenCalledWith(14, 14)
    expect(state.composer.composerEl.value.addFiles).not.toHaveBeenCalled()
  })

  it("highlights the hovered column and ignores drops outside it", async () => {
    shellDrop({ phase: "enter", paths: ["/a"] })
    await nextTick()
    expect(wrapper.classes()).toContain("ring-2")
    shellDrop({ phase: "drop", paths: ["/a"], x: 300 })
    await nextTick()
    expect(wrapper.classes()).not.toContain("ring-2")
    expect(state.composer.inputText.value).toBe("see OLD here")
  })

  it("does not insert paths without an active conversation", async () => {
    state.ctx.chat.activeTab = null
    await nextTick()
    shellDrop({ phase: "drop", paths: ["/a"] })
    expect(state.composer.inputText.value).toBe("see OLD here")
    expect(state.composer.onInputChanged).not.toHaveBeenCalled()
  })

  it("keeps browser file drops on the attachment path", async () => {
    const file = new File(["test"], "note.txt", { type: "text/plain" })
    await wrapper.trigger("drop", { dataTransfer: { types: ["Files"], files: [file] } })
    expect(state.composer.composerEl.value.addFiles).toHaveBeenCalledWith([file], undefined, "drop")
    expect(state.composer.inputText.value).toBe("see OLD here")
  })
})
