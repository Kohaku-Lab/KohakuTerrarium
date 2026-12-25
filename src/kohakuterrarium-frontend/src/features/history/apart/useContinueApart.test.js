import { flushPromises, mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { expect, it, vi } from "vitest"
import { defineComponent, h, ref } from "vue"

import ChatMessage from "@/features/chat/message/ChatMessage.vue"
import { provideContinueApart } from "@/features/history/apart/useContinueApart"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"

it("opens a copy up to that version of the answer, and is not offered without a session here", async () => {
  setActivePinia(createPinia())
  const fork = vi
    .spyOn(sessionAPI, "forkAfter")
    .mockResolvedValue({ name: "saved-fork-1", on_node: "desk" })
  const create = vi.spyOn(useTabsStore(), "createSession").mockResolvedValue("graph_2")
  vi.spyOn(useInstancesStore(), "fetchAll").mockResolvedValue()
  const saved = ref("")
  const message = {
    id: "a",
    role: "assistant",
    parts: [{ type: "text", content: "Two." }],
    turnIndex: 2,
    branchId: 3,
  }
  const Host = defineComponent({
    setup() {
      provideContinueApart(() => saved.value)
      return () =>
        ["alice", "ch:team"].map((tabId) =>
          h(ChatMessage, { message, messageIdx: 0, tabId, key: tabId }),
        )
    },
  })
  const w = mount(Host)
  const buttons = () => w.findAll('[data-test="continue-apart"]')
  expect(buttons()).toHaveLength(0)
  saved.value = "saved"
  await flushPromises()
  // The one of the creature; a channel has no turns to go on from.
  expect(buttons()).toHaveLength(1)
  await buttons()[0].trigger("click")
  await flushPromises()
  expect(fork).toHaveBeenCalledWith("saved", { turn: 2, branch: 3, agent: "alice" })
  expect(create.mock.lastCall[0]).toMatchObject({
    kind: "resume",
    sessionName: "saved-fork-1",
    onNode: "desk",
  })
})
