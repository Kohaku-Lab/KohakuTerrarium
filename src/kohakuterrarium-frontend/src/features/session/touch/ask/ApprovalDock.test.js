import { flushPromises } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest"
import { defineComponent, h, reactive, ref } from "vue"

const answer = vi.hoisted(() => vi.fn(() => true))
vi.mock("@/features/waiting/useWaiting", () => ({ useWaiting: () => ({ answer }) }))

import ApprovalDock from "./ApprovalDock.vue"
import { mountInSession } from "@/features/session/testing/phoneHost"
import { SETTLE_MS } from "@/state/waiting/useSettledTap"

const ask = (key, who, extra = {}) => ({
  key,
  who,
  tab: who === "lead" ? "root" : who,
  message: {
    id: `m-${key}`,
    uiEventType: "confirm",
    eventId: key,
    payload: {
      tool: "bash",
      cwd: "/work",
      args: [{ name: "command", value: "pytest" }],
      options: [{ id: "allow_once" }, { id: "allow_session" }, { id: "deny" }],
    },
  },
  ...extra,
})

function dock(props) {
  const state = reactive({ asks: [], tight: false, atEnd: true, ...props })
  const asking = ref("")
  const find = vi.fn()
  const Host = defineComponent({
    setup: () => () =>
      h(ApprovalDock, {
        ...state,
        asking: asking.value,
        "onUpdate:asking": (key) => (asking.value = key),
        onFind: find,
      }),
  })
  // The sheet is drawn beside the dock, and its elements stay the same.
  const stubs = { teleport: { template: "<div><slot /></div>" } }
  return { ...mountInSession(Host, { stubs }), state, asking, find }
}

const at = (wrapper, name) => wrapper.find(`[data-test='${name}']`)

/** Every button that lets the call run, in the card and in the sheet. */
const GRANTS = "[data-test$='allow'], [data-test='prompt-always']"
async function tapEveryGrant(wrapper) {
  for (const button of wrapper.findAll(GRANTS)) await button.trigger("click")
}

beforeEach(() => {
  vi.useFakeTimers()
  setActivePinia(createPinia())
  answer.mockClear()
  vi.stubGlobal(
    "IntersectionObserver",
    class {
      constructor(cb) {
        this.cb = cb
      }
      observe() {
        this.cb([{ isIntersecting: true }])
      }
      disconnect() {}
    },
  )
})
afterEach(() => {
  vi.useRealTimers()
  vi.unstubAllGlobals()
})
const settle = async () => {
  await flushPromises()
  vi.advanceTimersByTime(SETTLE_MS)
  await flushPromises()
}

describe("ApprovalDock", () => {
  it("shows the open creature's approval to answer in place", async () => {
    const { wrapper, asking } = dock({ asks: [ask("a", "lead")] })
    expect(asking.value).toBe("a")
    await tapEveryGrant(wrapper)
    expect(answer).not.toHaveBeenCalled()
    await settle()
    await at(wrapper, "prompt-allow").trigger("click")
    expect(answer).toHaveBeenCalledOnce()
    expect(answer.mock.calls[0].slice(0, 2)).toEqual([
      expect.objectContaining({ key: "a" }),
      "allow_once",
    ])
  })

  const ways = {
    "the line of another creature": { asks: [ask("b", "worker")] },
    "the line while there is little room": { asks: [ask("a", "lead")], tight: true },
  }
  for (const [name, props] of Object.entries(ways)) {
    it(`grants nothing on the second tap that opens it from ${name}`, async () => {
      const { wrapper } = dock(props)
      await settle()
      expect(wrapper.findAll(GRANTS)).toHaveLength(0)
      await at(wrapper, "approval-line").trigger("click")
      expect(wrapper.findAll(GRANTS).length).toBeGreaterThan(0)
      await tapEveryGrant(wrapper)
      expect(answer).not.toHaveBeenCalled()
      await settle()
      await wrapper.find("[data-test$='allow']").trigger("click")
      expect(answer).toHaveBeenCalledOnce()
    })
  }

  it("grants nothing on the second tap that opens a card put away before", async () => {
    const { wrapper } = dock({ asks: [ask("a", "lead")] })
    await settle()
    await at(wrapper, "prompt-collapse").trigger("click")
    expect(at(wrapper, "prompt-allow").exists()).toBe(false)
    await settle()
    await at(wrapper, "approval-line").trigger("click")
    await tapEveryGrant(wrapper)
    expect(answer).not.toHaveBeenCalled()
  })

  it("grants nothing right after the keyboard closed and the card took the line's place", async () => {
    const { wrapper, state } = dock({ asks: [ask("a", "lead")], tight: true })
    await settle()
    expect(at(wrapper, "prompt-allow").exists()).toBe(false)
    state.tight = false
    await flushPromises()
    await tapEveryGrant(wrapper)
    expect(answer).not.toHaveBeenCalled()
  })

  it("leads to a creature whose question is not loaded, and to a plain question in the transcript", async () => {
    const plain = ask("q", "lead", { message: { id: "m9", uiEventType: "ask_text", payload: {} } })
    const { wrapper, chat, state, find } = dock({ asks: [ask("b", "worker", { message: null })] })
    await at(wrapper, "approval-line").trigger("click")
    expect(chat.activeTab).toBe("worker")
    chat.activeTab = "root"
    Object.assign(state, { asks: [plain], atEnd: false })
    await flushPromises()
    await at(wrapper, "approval-line").trigger("click")
    expect(find).toHaveBeenCalledWith("m9")
    state.atEnd = true
    await flushPromises()
    expect(at(wrapper, "approval-line").exists()).toBe(false)
  })
})
