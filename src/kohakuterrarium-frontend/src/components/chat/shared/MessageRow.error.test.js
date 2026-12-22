import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it } from "vitest"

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
