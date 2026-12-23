import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import { _replayEvents, useChatStore } from "@/stores/chat"
import { useLocaleStore } from "@/stores/locale"

import ChatMessage from "../ChatMessage.vue"

const row = (content) =>
  mount(ChatMessage, {
    props: {
      message: { id: "e1", role: "error", errorType: "Stopped", content },
      messageIdx: 0,
      tabId: "main",
    },
  }).get(".kt-conversation-banner.is-error")

describe("an error in the chat", () => {
  beforeEach(() => setActivePinia(createPinia()))

  it("is amber for a turn that was stopped and red for one that failed, live and from history", () => {
    const ends = [
      { error_type: "Stopped", error: "the same call was refused 10 times", stopped: true },
      { error_type: "Stopped", error: "a provider error of that name" },
    ]
    const chat = useChatStore()
    chat.tabs = ["main"]
    chat.messagesByTab = { main: [] }
    for (const end of ends)
      chat._onMessage({
        type: "activity",
        activity_type: "processing_error",
        source: "main",
        ...end,
      })
    const replayed = _replayEvents(
      [],
      ends.map((end, i) => ({ type: "processing_error", event_id: i + 1, ...end })),
    ).messages
    for (const messages of [chat.messagesByTab.main, replayed]) {
      const errors = messages.filter((m) => m.role === "error")
      const tones = errors.map((message) =>
        mount(ChatMessage, { props: { message, messageIdx: 0, tabId: "main" } })
          .get(".kt-conversation-banner")
          .classes(),
      )
      expect(tones.map((c) => c.includes("is-stopped"))).toEqual([true, false])
      expect(tones.map((c) => c.includes("is-error"))).toEqual([false, true])
    }
  })

  it("says that a turn was stopped and why in the user's language, and keeps other reasons", () => {
    useLocaleStore().setLocale("de")
    const shown = (content, stopped) =>
      mount(ChatMessage, {
        props: {
          message: { id: "e1", role: "error", errorType: "Stopped", content, stopped },
          messageIdx: 0,
          tabId: "main",
        },
      })
        .get("[data-test='error-row']")
        .text()
    const refused = "the same call was refused 10 times (bash)"
    expect(shown(refused, true)).toBe("Gestopptderselbe Aufruf wurde 10-mal abgelehnt (bash)")
    expect(shown("budget used up", true)).toBe("Gestopptbudget used up")
    expect(shown(refused, false)).toContain(refused)
    useLocaleStore().setLocale("en")
  })

  it("is a plain row when the row says all of it", async () => {
    for (const content of ["the same call was refused 10 times (bash)", "one line\n", ""]) {
      const box = row(content)
      expect(box.text()).toContain(content.trim())
      expect(box.find("[role='button']").exists()).toBe(false)
      expect(box.find(".i-carbon-chevron-down").exists()).toBe(false)
      await box.get("[data-test='error-row']").trigger("click")
      expect(box.element.children).toHaveLength(1)
    }
  })

  it("opens when there is more than the row shows", async () => {
    for (const content of ["boom\nTraceback: line 2", `${"x".repeat(90)} end`]) {
      const box = row(content)
      expect(box.text()).not.toContain(content.slice(-4))
      expect(box.find(".i-carbon-chevron-down").exists()).toBe(true)
      await box.get("[role='button']").trigger("click")
      expect(box.text()).toContain(content.slice(-4))
    }
  })
})
