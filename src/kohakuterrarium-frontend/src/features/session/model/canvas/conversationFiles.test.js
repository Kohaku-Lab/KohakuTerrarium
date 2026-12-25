import { mount } from "@vue/test-utils"
import { createPinia } from "pinia"
import { expect, it, vi } from "vitest"
import { h } from "vue"

vi.mock("@/features/session/model/sessionContext", () => ({ useSessionV2: () => ({}) }))

import { SenderFiles } from "./conversationFiles"

it("leaves the mark by which a reader comes back on the row of another creature", () => {
  const row = () => h("article", "done")
  const wrapper = mount(
    () => h("div", h(SenderFiles, { sender: "tests", "data-message-key": "m7" }, { default: row })),
    { global: { plugins: [createPinia()] } },
  )
  expect(wrapper.get("article").attributes("data-message-key")).toBe("m7")
})
