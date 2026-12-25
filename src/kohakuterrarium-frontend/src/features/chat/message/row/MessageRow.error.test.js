import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { ref } from "vue"

import { _replayEvents, useChatStore } from "@/features/chat/store/chat"
import { activeSection } from "@/state/settings/settingsNav"
import { packagesAPI, registryAPI, terrariumAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useLocaleStore } from "@/platform/i18n/locale"
import { useI18n } from "@/platform/i18n/i18n"
import { loadLocale } from "@/platform/i18n/locales"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import ConversationMessage from "./ConversationMessage.js"
import { useMoreAllowed } from "@/features/chat/column/useMoreAllowed"
import { AFTER_LIMIT } from "@/features/chat/message/refused/messageError.js"
import { AFTER_REFUSAL, saidInResult } from "@/features/chat/message/refused/refusal.js"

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

  it("says first when the model's service answers again, live and from history", () => {
    const end = { error_type: "RateLimitError", error: "Weekly limit reached." }
    end.returns_at = new Date(2031, 4, 6, 19, 42).toISOString()
    const chat = useChatStore()
    chat.tabs = ["main"]
    chat.messagesByTab = { main: [] }
    const live = { type: "activity", activity_type: "processing_error", source: "main" }
    chat._onMessage({ ...live, ...end })
    const saved = [{ type: "processing_error", event_id: 1, ...end }]
    for (const messages of [chat.messagesByTab.main, _replayEvents([], saved).messages]) {
      const message = messages.find((m) => m.role === "error")
      const props = { message, messageIdx: 0, tabId: "main" }
      const shown = mount(ChatMessage, { props }).get("[data-test=error-row]").text()
      expect(shown).toMatch(/May 6.*42/)
      const whole = mount(ConversationMessage, { props: { message } }).text()
      expect(whole).toMatch(/May 6[\s\S]*Weekly limit reached\./)
    }
  })

  it("lets the user go on beyond a money limit from the last ended turn only", async () => {
    const parts = { code: "cost_reached", limit: "1.00", used: "1.20", more: "1.00" }
    const end = { type: "processing_error", error_type: "Stopped", error: "the money limit" }
    const [first, second] = [1, 3].map((event_id) => ({
      ...end,
      event_id,
      stopped: true,
      stop_parts: parts,
    }))
    const asked = { type: "user_message", event_id: 2, content: "and now?" }
    // The turn that a goal is given after it ends without a word.
    const silent = [
      { type: "processing_start", event_id: 4 },
      { type: "processing_end", event_id: 5 },
    ]
    const saved = _replayEvents([], [first, asked, second, ...silent]).messages
    expect(saved.at(-1).role).toBe("assistant")
    const messages = saved.filter((row) => row.role === "error")
    const goOn = vi.spyOn(terrariumAPI, "goOn").mockResolvedValue({})
    const processing = ref(false)
    const creature = ref({ creature_id: "ann-1" })
    const way = useMoreAllowed({
      messages: ref(saved),
      processing,
      sessionId: () => "s",
      creature,
    })
    const global = { provide: { [AFTER_LIMIT]: way } }
    const rows = messages.map((message) =>
      mount(ChatMessage, { props: { message, messageIdx: 0, tabId: "main" }, global }),
    )
    const button = (at) => rows[at].find("[data-action=allow-more]")
    expect(rows[1].text()).toContain("$1.20")
    expect([button(0).exists(), button(1).exists()]).toEqual([false, true])
    await button(1).trigger("click")
    expect(goOn).toHaveBeenCalledWith("s", "ann-1", { more: true })
    processing.value = true
    await flushPromises()
    expect(button(1).exists()).toBe(false)
  })

  describe("of a refusal of the model's service", () => {
    const refusals = {
      key: { kind: "key", service: "Acme", provider: "acme", said: "bad key" },
      credit: { kind: "credit", service: "Acme", page: "https://acme.test/pay" },
      context: { kind: "context", service: "Acme", model: "m" },
      content: { kind: "content", service: "Acme" },
      own: { kind: "away", service: "Acme", provider: "acme", own: true },
      expired: { kind: "expired", service: "Acme", provider: "acme" },
      outside: { kind: "sign_in", service: "Acme", provider: "acme", command: "acme login" },
      program: { kind: "program", service: "Acme", provider: "acme", note: "Acme 1.4 is too old." },
    }
    const ways = { model: vi.fn(), compact: vi.fn() }
    const mounted = (refusal, provide = { [AFTER_REFUSAL]: ways }) => {
      const event = { error_type: "APIStatusError", error: "Error code: 400", refusal }
      const saved = [{ type: "processing_error", event_id: 1, ...event }]
      const [message] = _replayEvents([], saved).messages
      const props = { message, messageIdx: 0, tabId: "main" }
      return mount(ChatMessage, { props, global: { provide } })
    }
    const buttons = (row) =>
      row.findAll("[data-action]").map((b) => b.attributes("data-action").replace("refused-", ""))

    it("offers what helps, the best first, and never the name of an exception", async () => {
      const offered = Object.entries(refusals).map(([name, refusal]) => {
        const row = mounted(refusal)
        expect(row.text()).not.toMatch(/APIStatusError|Error code|chat\.refused|undefined/)
        return [name, buttons(row)]
      })
      expect(Object.fromEntries(offered)).toEqual({
        key: ["open", "model"],
        credit: ["pay", "model"],
        context: ["compact", "model"],
        content: ["model"],
        own: ["open", "model"],
        expired: ["open", "model"],
        outside: ["copy", "model"],
        program: ["model"],
      })
      await mounted(refusals.context).get("[data-action=refused-compact]").trigger("click")
      expect(ways.compact).toHaveBeenCalledOnce()
      expect(mounted(refusals.outside).get("[data-test=refused-command]").text()).toBe("acme login")
      expect(mounted(refusals.program).text()).toContain("Acme 1.4 is too old.")
      expect(mounted(refusals.expired).text()).toContain("kt login acme")
      const resend = { ...refusals.outside, again: true }
      expect(mounted(resend).text()).toContain("send it again")
      await mounted(refusals.key).get("[data-action=refused-open]").trigger("click")
      expect(activeSection.value).toBe("providers")
    })

    it("offers only what the person and the place can do", () => {
      expect(buttons(mounted(refusals.key, {}))).toEqual(["open"])
      useAuthStore().capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
      expect(buttons(mounted(refusals.key))).toEqual(["model"])
      expect(mounted(refusals.outside).text()).not.toContain("acme login")
    })

    it("shows a kind that a newer server tells by the server's own words", () => {
      const row = mounted({ kind: "weather", service: "Acme" })
      expect(row.text()).toContain("Error code: 400")
    })

    it("is told in the language of the user where a sub-agent met it", async () => {
      await loadLocale("de")
      useLocaleStore().locale = "de"
      const { t } = useI18n()
      const line = "Acme v1.2 does not accept the key. It said: No: it is not.\nThe rest."
      const shown = saidInResult(t, `ERROR: ${line}`)
      expect(shown).toContain(t("chat.refused.title.key", { service: "Acme v1.2" }))
      expect(shown).toMatch(/No: it is not\.\s+The rest\.$/)
      expect(saidInResult(t, "ERROR: file not found")).toBe("")
      useLocaleStore().locale = "en"
    })
  })

  describe("of a turn without a model", () => {
    const said = (why) =>
      `This creature has no usable model yet: ${why}. Once one is set up (a key or sign-in and a default model, or a model picked for this session), send the message again: the conversation is kept.`
    const mounted = (content) =>
      mount(ChatMessage, {
        props: {
          message: { id: "e1", role: "error", errorType: "RuntimeError", content },
          messageIdx: 0,
          tabId: "main",
        },
      })

    it("sends somebody who may not connect one to whoever runs this KT", () => {
      useAuthStore().capabilitiesByHost = { _same_origin: { multi_user: { enabled: true } } }
      const row = mounted(said("No LLM model configured and no default model set"))
      expect(row.find("[data-action=connect-model]").exists()).toBe(false)
      expect(row.text()).toContain("Ask whoever runs this KT")
    })

    it("installs the package that its machine lacks, and says why when that fails", async () => {
      // The reason as llm/profiles/backend_registry.py writes it.
      const lacks =
        "Model 'tide' needs the package 'harbour', which is not installed on this machine. Install it there in the Library, or with: kt install @harbour"
      expect(mounted(said(lacks)).find("[data-action=install-package]").exists()).toBe(false)

      useChatStore()._machineByTab = { main: "desk" }
      const bring = vi.spyOn(registryAPI, "bring").mockRejectedValueOnce(new Error("no answer"))
      const row = mounted(said(lacks))
      const button = () => row.find("[data-action=install-package]")
      await button().trigger("click")
      await flushPromises()
      expect(row.get("[role=alert]").text()).toBe("no answer")
      bring.mockResolvedValueOnce({})
      await button().trigger("click")
      await flushPromises()
      expect(bring.mock.lastCall).toEqual(["harbour", "desk"])
      expect([button().exists(), row.find("[role=alert]").exists()]).toEqual([false, false])
      bring.mockRestore()

      // The same row after a reload, when the machine has it already.
      const list = vi.spyOn(packagesAPI, "list").mockResolvedValue([{ name: "harbour" }])
      const again = mounted(said(lacks))
      await flushPromises()
      expect(list.mock.lastCall).toEqual([{ onNode: "desk" }])
      expect(again.find("[data-action=install-package]").exists()).toBe(false)
      list.mockRestore()
    })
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
        expect(text).toContain("Angehalten")
        expect(text).toContain("Derselbe Aufruf wurde 10-mal abgelehnt (bash)")
        expect(text).not.toContain("refused")
      }
    })

    it("says first which budget is used up and where it is set", () => {
      const why =
        "Budget exhausted: the limit of 3 tool calls is reached (option tool_call_budget of the plugin budget)."
      for (const text of texts({ ...end, stop_parts: { ...parts, why } })) {
        expect(text).toMatch(
          /^Angehalten\s*Die Grenze von 3 Werkzeugaufrufen.*Werkzeuge & Plugins → budget/,
        )
        expect(text).not.toContain("exhausted")
      }
    })

    it("shows the server's sentence for a reason without parts or with an unknown code", () => {
      for (const stop_parts of [undefined, { code: "someone_elses" }])
        for (const text of texts({ ...end, stop_parts })) {
          expect(text).toContain("Angehalten")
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
