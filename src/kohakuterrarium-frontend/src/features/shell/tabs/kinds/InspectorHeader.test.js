import { mount } from "@vue/test-utils"
import { createPinia, setActivePinia } from "pinia"
import { beforeEach, describe, expect, it, vi } from "vitest"
import { nextTick } from "vue"

import InspectorHeader from "./InspectorHeader.vue"
import { useChatStore } from "@/features/chat/store/chat"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"

beforeEach(() => {
  const storage = new Map()
  vi.stubGlobal("localStorage", {
    getItem: (k) => (storage.has(k) ? storage.get(k) : null),
    setItem: (k, v) => storage.set(k, String(v)),
    removeItem: (k) => storage.delete(k),
  })
  setActivePinia(createPinia())
})

function mountHeader(instance = null) {
  return mount(InspectorHeader, {
    props: {
      target: "g1",
      sessionName: "g1",
      instance: instance || {
        id: "g1",
        session_id: "g1",
        config_name: "root",
        type: "terrarium",
        status: "running",
      },
    },
    // The macro shell provides the scope; the header's no-arg
    // ``useChatStore()`` / ``useStatusStore()`` resolve through it.
    global: { provide: { "kt:scope": "g1" } },
  })
}

describe("the state of the session", () => {
  it("names the machine it waits for, also while no list has the session", async () => {
    const wrapper = mount(InspectorHeader, {
      props: { target: "g1" },
      global: { provide: { "kt:scope": "g1" } },
    })
    const cluster = useClusterStore()
    cluster.mode = "lab-host"
    cluster.away = [{ nodeId: "desk", since: null, sessions: ["g1"], creatures: {} }]
    await nextTick()
    expect(wrapper.find("[data-test='watch-status']").text()).toContain("desk")
    wrapper.unmount()
  })
})

describe("InspectorHeader — token total source (Bug 1)", () => {
  it("shows the backend graph summary total, not the partially-restored chat total", () => {
    // The exact blind spot: after a hard refresh only ONE creature's
    // usage was restored into the chat store (the WS open loads only
    // tabs[0]/active/channels), while the backend graph summary counts
    // every creature + sub-agent. The header must match the summary.
    const chat = useChatStore("g1")
    chat.tokenUsage = { root: { prompt: 100, completion: 50, cached: 0, total: 150 } }

    const detail = useSessionDetailStore("g1")
    detail.summary = {
      totals: { tokens: { prompt: 300, completion: 150, cached: 0 }, cost_usd: 0.75 },
    }

    const wrapper = mountHeader()
    const text = wrapper.text()
    // 300 + 150 = 450 (backend graph total), NOT 100 + 50 = 150 (the
    // single restored creature the chat store knows about).
    expect(text).toContain("450 tok")
    expect(text).not.toContain("150 tok")
    expect(wrapper.find("[data-test='watch-cost']").text()).toBe("$0.7500")
    wrapper.unmount()
  })
})

describe("InspectorHeader — per-creature info (Bug 2)", () => {
  it("keeps the described creature's model when a sibling's session_info arrives last", () => {
    const chat = useChatStore("g1")
    chat.tabs = ["root", "alice"]
    chat.activeTab = "alice"
    chat._handleActivity("alice", {
      activity_type: "session_info",
      agent_name: "alice",
      llm_name: "anthropic/claude-a",
      max_context: 1000,
    })
    chat._handleActivity("bob", {
      activity_type: "session_info",
      agent_name: "bob",
      llm_name: "openai/gpt-b",
      max_context: 1000,
    })

    const wrapper = mountHeader({ id: "g1", status: "running" })
    expect(wrapper.text()).toContain("claude-a")
    expect(wrapper.text()).not.toContain("openai/gpt-b")
    wrapper.unmount()
  })

  it("derives context % from the creature's context fill over its own window", () => {
    const chat = useChatStore("g1")
    chat.activeTab = "alice"
    chat.modelByTab.alice = { llmName: "p/m", maxContext: 200000 }
    chat._applyCreatureUsage(
      "alice",
      { prompt: 500000, completion: 1000, cached: 0, total: 501000 },
      50000,
    )

    const wrapper = mountHeader({ id: "g1", status: "running" })
    expect(wrapper.text()).toContain("25% ctx")
    wrapper.unmount()
  })
})
