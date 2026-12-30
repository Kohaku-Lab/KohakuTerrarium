// Inline-editor DOM contract only; jsdom does not measure browser geometry.
import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import { providePearlHost } from "@/features/canvas/cards/pearlHost.js"
import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { provideTalk } from "@/features/chat/message/talk/talk"
import { useChatStore } from "@/features/chat/store/chat"

describe("MessageRow app on the canvas", () => {
  const message = {
    role: "widget",
    eventId: "w1",
    renderer: "kt.app",
    surface: "canvas",
    title: "Plan",
    spec: {},
    state: {},
  }

  function mountHost(pearl, { deleted = false, cards = [], surface = "canvas" } = {}) {
    setActivePinia(createPinia())
    useChatStore().messagesByTab.main = cards
    const Host = defineComponent({
      setup() {
        if (pearl !== undefined)
          providePearlHost({
            creatureOf: () => "alice",
            store: { find: () => pearl, isDeleted: () => deleted },
            open: vi.fn(),
          })
        return () =>
          h(ChatMessage, { message: { ...message, surface }, messageIdx: 0, tabId: "main" })
      },
    })
    return mount(Host, { global: { stubs: { WidgetBlock: true } } })
  }
  function mountRow(pearl, options) {
    const wrapper = mountHost(pearl, options)
    return [
      wrapper.find("widget-block-stub").exists(),
      wrapper.find("[data-test='pearl-card']").exists(),
    ]
  }
  const pearl = (recorded) => {
    const version = { version_id: "v1", ids: ["v1"], number: 1, title: "Plan", recorded }
    return { pearl_id: "w1", versions: [version], latest: version }
  }

  it("leaves it to the version cards, or draws one card for an older session", () => {
    expect(mountRow(pearl(true))).toEqual([false, false])
    expect(mountRow(pearl(false))).toEqual([false, true])
  })

  it("leaves the app's own card on its last version without a card when a newer one is recorded", () => {
    const versions = [1, 2, 3].map((number) => ({
      version_id: `v${number}`,
      ids: [`v${number}`],
      number,
      title: `Plan ${number}`,
      recorded: number === 3,
    }))
    const wrapper = mountHost({ pearl_id: "w1", versions, latest: versions[2] })
    expect(wrapper.find("[data-test='pearl-card'] b").text()).toBe("Plan 2")
  })

  it("says once that a page was deleted instead of running it", () => {
    const cards = [{ role: "pearl", pearlId: "w1", versionId: "v1" }]
    expect(mountRow(null, { deleted: true })).toEqual([false, true])
    expect(mountRow(null, { deleted: true, cards })).toEqual([false, false])
    // The card of a page drawn in the conversation is only for its later versions.
    expect(mountRow(null, { deleted: true, cards, surface: "chat" })).toEqual([false, true])
  })

  it("keeps the widget where nothing lists pearls", () => {
    expect(mountRow(null)).toEqual([true, false])
    expect(mountRow(undefined)).toEqual([true, false])
  })
})

describe("a turn made by a typed skill", () => {
  it("shows the typed line, and the instructions on request", async () => {
    const pinia = createPinia()
    setActivePinia(pinia)
    const wrapper = mount(ChatMessage, {
      props: {
        message: {
          id: "u1",
          role: "user",
          content:
            'Please follow the "tidy" skill:\n\nLook at the diff.\n\nArguments the user provided: now',
        },
        messageIdx: 0,
        tabId: "main",
      },
      global: {
        plugins: [pinia],
        stubs: { MarkdownRenderer: { props: ["content"], template: "<p>{{ content }}</p>" } },
      },
    })
    const row = wrapper.get('[data-test="skill-turn"]')
    expect(row.text()).toContain("/tidy now")
    expect(row.text()).not.toContain("Look at the diff.")
    await row.get("button").trigger("click")
    expect(row.text()).toContain("Look at the diff.")
    wrapper.unmount()
  })
})

describe("an answer that reads like talking", () => {
  it("opens from one line to every step, and the run of its calls closes again", async () => {
    setActivePinia(createPinia())
    const call = (id, name) => ({ type: "tool", kind: "tool", id, name, args: {}, status: "done" })
    const parts = [
      call("c1", "read"),
      { type: "reasoning", text: "hm" },
      call("c2", "grep"),
      call("c3", "glob"),
      { type: "text", content: "There." },
    ]
    const Steps = defineComponent({
      emits: ["toggle"],
      setup:
        (_, { emit }) =>
        () =>
          h("button", { class: "steps", onClick: () => emit("toggle") }),
    })
    const Host = defineComponent({
      setup() {
        provideTalk({ writeTo: () => "", folds: () => true, doing: () => "", Steps })
        const message = { role: "assistant", id: "m1", parts }
        return () => h(ChatMessage, { message, messageIdx: 0, tabId: "main" })
      },
    })
    const wrapper = mount(Host)
    const shown = () => ["read", "grep", "glob"].map((name) => wrapper.text().includes(name))
    expect(wrapper.findAll(".steps")).toHaveLength(1)
    expect(shown()).toEqual([false, false, false])
    await wrapper.find(".steps").trigger("click")
    const run = wrapper.find("[data-calls] [data-testid=tool-toggle]")
    expect(run.attributes("aria-expanded")).toBe("true")
    expect(shown()).toEqual([true, true, true])
    await run.trigger("click")
    expect(run.attributes("aria-expanded")).toBe("false")
  })
})
