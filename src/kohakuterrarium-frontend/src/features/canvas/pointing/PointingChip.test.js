import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { providePearlHost } from "@/features/canvas/cards/pearlHost"
import { POINTING_MIME } from "@/features/files/reference/pointing"

const part = {
  type: "file",
  file: {
    name: "Plan · us-east-1",
    mime: POINTING_MIME,
    content: JSON.stringify({ pearl_id: "w1", version: 1 }),
  },
}
const message = {
  id: "m1",
  role: "user",
  content: "make it red",
  contentParts: [{ type: "text", text: "make it red" }, part],
}
const versions = [
  { number: 1, version_id: "v1" },
  { number: 2, version_id: "v2" },
]

beforeEach(() => setActivePinia(createPinia()))

function show(find) {
  const open = vi.fn()
  const Host = defineComponent({
    setup() {
      if (find) providePearlHost({ creatureOf: (tab) => `of ${tab}`, store: { find }, open })
      return () => h(ChatMessage, { message, messageIdx: 0, tabId: "main" })
    },
  })
  const chip = mount(Host, { global: { stubs: { MarkdownRenderer: true } } }).find(
    "[data-test='pointing-chip']",
  )
  return { chip, open }
}

describe("what a sent message points at", () => {
  it("is shown by name, and opens the version it was", async () => {
    const { chip, open } = show(() => ({ versions }))
    expect(chip.text()).toBe("Plan · us-east-1")
    await chip.trigger("click")
    expect(open).toHaveBeenCalledWith("of main", "w1", "v1")
  })

  it("is only a name where the pearl is gone or there is no canvas", () => {
    for (const find of [() => null, null]) {
      const { chip } = show(find)
      expect(chip.text()).toBe("Plan · us-east-1")
      expect(chip.element.tagName).toBe("SPAN")
    }
  })
})
