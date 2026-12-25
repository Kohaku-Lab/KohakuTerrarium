import { beforeEach, describe, expect, it, vi } from "vitest"

const openConversation = vi.fn()
let instances = []

vi.mock("@/features/chat/store/chat", () => ({
  useChatStore: () => ({ openTab: openConversation }),
}))

vi.mock("@/features/shell/store/instances", () => ({
  useInstancesStore: () => ({
    get list() {
      return instances
    },
  }),
}))

import { createPinia, setActivePinia } from "pinia"

import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { attentionTargetLabel, navigateToAttention } from "./attentionNavigation"

describe("navigateToAttention", () => {
  beforeEach(() => {
    vi.clearAllMocks()
    setActivePinia(createPinia())
    instances = []
  })

  it("shows the chat of the session and the conversation in it, whatever its tab shows", async () => {
    const tabs = useTabsStore()
    tabs.openTab({ kind: "attach", id: "attach:graph-a", target: "graph-a" })
    expect(navigateToAttention({ scope: "graph-a", tab: "reviewer" })).toBe(true)

    expect(tabs.activeId).toBe("attach:graph-a")
    expect(tabs.takeWantedChat("graph-a")).toBeTruthy()
    await vi.waitFor(() => expect(openConversation).toHaveBeenCalledWith("reviewer"))
  })
})

describe("attentionTargetLabel", () => {
  beforeEach(() => {
    instances = [
      {
        id: "graph-a",
        graph_id: "graph-a",
        session_id: "graph-a",
        session_name: "review-team",
        creatures: [
          { name: "root", creature_id: "c1" },
          { name: "reviewer", creature_id: "c2" },
        ],
      },
    ]
  })

  it("combines the session and creature names", () => {
    expect(attentionTargetLabel({ scope: "graph-a", tab: "reviewer" })).toBe(
      "review-team · reviewer",
    )
    instances[0].session_name = "reviewer"
    expect(attentionTargetLabel({ scope: "graph-a", tab: "reviewer" })).toBe("reviewer")
  })

  it("resolves the root tab alias to the privileged creature's real name", () => {
    // The privileged creature's WS source (e.g. "orchestrator") is rewritten
    // to the tab key "root" by _tabForSource; the label must show the real
    // creature name, not "root".
    instances[0].creatures = [
      { name: "orchestrator", creature_id: "c1", is_root: true },
      { name: "reviewer", creature_id: "c2" },
    ]
    instances[0].has_root = true
    expect(attentionTargetLabel({ scope: "graph-a", tab: "root" })).toBe(
      "review-team · orchestrator",
    )
  })

  it("matches lenient identities (graph id, session id, creature id)", () => {
    instances[0].graph_id = "g-777"
    expect(attentionTargetLabel({ scope: "g-777", tab: "reviewer" })).toBe("review-team · reviewer")
    expect(attentionTargetLabel({ scope: "c2", tab: "reviewer" })).toBe("review-team · reviewer")
  })

  it("does not leak the default routing placeholder as a session name", () => {
    // Detached/editor windows bind the default chat store; scope "default"
    // is not an instance identity.
    expect(attentionTargetLabel({ scope: "default", tab: "reviewer" })).toBe("reviewer")
  })
})
