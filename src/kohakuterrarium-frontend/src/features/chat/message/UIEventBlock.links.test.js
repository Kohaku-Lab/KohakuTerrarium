import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

import UIEventBlock from "./UIEventBlock.vue"

const MarkdownStub = {
  props: ["content", "origin"],
  template: `<div class="md" :data-origin="origin">{{ content }}</div>`,
}

function mountCard(actions) {
  return mount(UIEventBlock, {
    props: {
      message: {
        role: "ui_event",
        uiEventType: "card",
        interactive: false,
        replied: false,
        superseded: false,
        timedOut: false,
        payload: { title: "Docs", actions },
      },
    },
    global: { stubs: { MarkdownRenderer: MarkdownStub } },
  })
}

describe("UIEventBlock — shared card link policy", () => {
  // ``useI18n`` resolves the shared locale store, so the component needs an
  // active pinia; the default ``en`` dictionary supplies the production labels.
  beforeEach(() => setActivePinia(createPinia()))

  it("resolves a relative link action against the Dashboard browser origin", () => {
    const wrapper = mountCard([{ id: "open", label: "Open", style: "link", url: "/sessions/abc" }])
    const anchor = wrapper.get("a")
    expect(anchor.attributes("href")).toBe(`${window.location.origin}/sessions/abc`)
  })

  it("drops a javascript: link action and keeps the safe absolute one", () => {
    const wrapper = mountCard([
      { id: "bad", label: "Bad", style: "link", url: "javascript:alert(1)" },
      { id: "good", label: "Good", style: "link", url: "https://example.com" },
    ])
    const anchors = wrapper.findAll("a")
    expect(anchors).toHaveLength(1)
    expect(anchors[0].attributes("href")).toBe("https://example.com/")
  })
})
