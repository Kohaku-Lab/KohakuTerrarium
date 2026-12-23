import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it } from "vitest"

import { _replayEvents, useChatStore } from "@/features/chat/store/chat"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLocale } from "@/platform/i18n/locales"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import ConversationMessage from "./ConversationMessage.js"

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

  describe("of a stopped turn, in the language of the user", () => {
    const parts = { code: "repeat_refused", count: 10, tool: "bash" }
    const end = {
      error_type: "Stopped",
      error: "the same call was refused 10 times (bash)",
      stopped: true,
      stop_parts: parts,
    }

    beforeEach(async () => {
      await loadLocale("de")
      useLocaleStore().locale = "de"
    })
    afterEach(() => {
      useLocaleStore().locale = "en"
    })

    const texts = (event) => {
      const chat = useChatStore()
      chat.tabs = ["main"]
      chat.messagesByTab = { main: [] }
      chat._onMessage({
        type: "activity",
        activity_type: "processing_error",
        source: "main",
        ...event,
      })
      const events = [
        { type: "processing_error", event_id: 1, ...event },
        { type: "activity", activity_type: "processing_error", event_id: 2, ...event },
      ]
      const recorded = events.map((e) => _replayEvents([], [e]).messages)
      return [chat.messagesByTab.main, ...recorded].flatMap((messages) => {
        const message = messages.find((m) => m.role === "error")
        return [
          mount(ChatMessage, { props: { message, messageIdx: 0, tabId: "main" } }).text(),
          mount(ConversationMessage, { props: { message } }).text(),
        ]
      })
    }

    it("builds the reason from its parts, live and from history", () => {
      for (const text of texts(end)) {
        expect(text).toContain("Gestoppt")
        expect(text).toContain("Derselbe Aufruf wurde 10-mal abgelehnt (bash)")
        expect(text).not.toContain("refused")
      }
    })

    it("shows the server's sentence for a reason without parts or with an unknown code", () => {
      for (const stop_parts of [undefined, { code: "someone_elses" }])
        for (const text of texts({ ...end, stop_parts })) {
          expect(text).toContain("Gestoppt")
          expect(text).toContain("the same call was refused 10 times (bash)")
          expect(text).not.toContain("chat.stopped")
        }
    })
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
