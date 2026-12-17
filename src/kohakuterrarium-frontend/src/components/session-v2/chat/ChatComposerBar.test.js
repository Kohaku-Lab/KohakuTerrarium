import { shallowMount } from "@vue/test-utils"
import { describe, expect, it, vi } from "vitest"
import { reactive, ref } from "vue"

vi.mock("@/composables/useDensity", async () => {
  const { ref } = await import("vue")
  return { useDensity: () => ({ isCompact: ref(false) }) }
})
vi.mock("@/stores/locale", () => ({ useLocaleStore: () => ({ locale: "en" }) }))

import ChatComposerBar from "./ChatComposerBar.vue"

function makeComposer() {
  return {
    slash: {
      open: ref(false),
      loading: ref(false),
      error: ref(null),
      entries: ref([]),
      selectedIndex: ref(0),
      activeDescendant: ref(null),
      reopen: vi.fn(),
    },
    inputText: ref(""),
    attachments: ref([]),
    composerEl: ref(null),
    processing: ref(true),
    placeholder: ref(""),
    labels: ref({}),
  }
}

describe("ChatComposerBar", () => {
  it("sends a queued message now by interrupting its tab's turn", async () => {
    const chat = reactive({
      queuedMessagesByTab: { alice: [{ id: "u_1", eventId: "c_1", content: "hi" }] },
      messagesByTab: {},
      interrupt: vi.fn(),
      cancelQueuedMessage: vi.fn(),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })

    await wrapper.find("button[title='Send now (stops the current reply)']").trigger("click")

    expect(chat.interrupt).toHaveBeenCalledWith("alice", "c_1")
    expect(chat.cancelQueuedMessage).not.toHaveBeenCalled()
    expect(
      wrapper.find("button[title='Send now (stops the current reply)']").attributes("aria-label"),
    ).toBe("Send now (stops the current reply)")
    wrapper.unmount()
  })

  it("does not send a message while its cancellation is pending", async () => {
    const chat = reactive({
      queuedMessagesByTab: {
        alice: [{ id: "u_1", eventId: "c_1", content: "hi", cancelling: true }],
      },
      messagesByTab: {},
      interrupt: vi.fn(),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })
    const button = wrapper.find("button[title='Send now (stops the current reply)']")
    expect(button.attributes("disabled")).toBeDefined()
    await button.trigger("click")
    expect(chat.interrupt).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it("disables every Send now while one send-now is in flight", () => {
    const chat = reactive({
      queuedMessagesByTab: {
        alice: [
          { id: "u_1", eventId: "c_1", content: "first" },
          { id: "u_2", eventId: "c_2", content: "second" },
        ],
      },
      messagesByTab: {},
      sendNowByTab: { alice: "c_1" },
      interrupt: vi.fn(),
    })
    const wrapper = shallowMount(ChatComposerBar, {
      props: { composer: makeComposer(), chat, tabKey: "alice" },
    })

    const buttons = wrapper.findAll("button[title='Send now (stops the current reply)']")
    expect(buttons).toHaveLength(2)
    for (const button of buttons) {
      expect(button.attributes("disabled")).toBeDefined()
    }
    wrapper.unmount()
  })

  it("only shows the queue belonging to the displayed conversation", () => {
    const wrapper = shallowMount(ChatComposerBar, {
      props: {
        composer: makeComposer(),
        chat: reactive({
          queuedMessagesByTab: { bob: [{ id: "u_2", content: "other" }] },
          messagesByTab: {},
        }),
        tabKey: "alice",
      },
    })
    expect(wrapper.find("button[title='Send now (stops the current reply)']").exists()).toBe(false)
    wrapper.unmount()
  })
})
