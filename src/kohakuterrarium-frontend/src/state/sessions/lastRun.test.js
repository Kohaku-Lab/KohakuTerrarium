import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const answers = vi.hoisted(() => ({ rows: [], session: null }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return {
    ...real,
    terrariumAPI: {
      ...real.terrariumAPI,
      getHistoryPage: async () => ({ events: [], messages: [] }),
    },
    sessionAPI: {
      ...real.sessionAPI,
      listOpen: async () => answers.rows,
      // The list tells of the new run before the start has answered.
      resume: async () => {
        answers.rows = answers.rows.map((row) => ({ ...row, runtime_id: "run2", is_live: true }))
        await useConversationsStore().fetchAll({ force: true })
        return { instance_id: "run2", session_name: "team" }
      },
    },
  }
})
vi.mock("@/state/resume/workdirPrompt", () => ({
  prepareWorkspaceResume: async () => ({ action: "resume" }),
}))

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor, moveDrafts } from "@/features/chat/composer/drafts"
import { useConversationsStore } from "@/state/sessions/conversations"
import { useInstancesStore } from "@/state/sessions/instances"
import { alsoHandOver } from "@/state/sessions/lastRun"
import { followJoined } from "@/features/shell/tabs/kinds/session/followJoined"
import { registerTabKind } from "@/state/tabs/tabKindRegistry"
import { useTabsStore } from "@/state/tabs/tabs"

alsoHandOver(moveDrafts)

const ANNA = { name: "anna", creature_id: "1" }
const OTTO = { name: "otto", creature_id: "2" }
const TEAM = { type: "terrarium", creatures: [ANNA, OTTO], channels: [] }

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  registerTabKind({ kind: "attach", component: { template: "<div />" } })
})

it.each([
  ["chosen", "otto", [ANNA, OTTO]],
  ["shown by itself", "anna", [OTTO, ANNA]],
])(
  "a team goes on at the creature that was %s, with what was typed",
  async (_, read, creatures) => {
    const conversations = useConversationsStore()
    const row = { id: "c", conversation_id: "c", config_name: "team" }
    answers.rows = [{ ...row, runtime_id: "run1", saved_name: "first", is_live: true }]
    await conversations.fetchAll()
    const before = useChatStore("run1")
    before.initForInstance({ ...TEAM, id: "run1", graph_id: "run1" }, { autoReconnect: false })
    expect(before.activeTab).toBe("anna")
    if (read === "otto") before.openTab(read)
    localStorage.setItem(draftKeyFor("run1", read), "half a thought")

    // Ended and its tab closed; the team is saved under another file name.
    // An id may come back: what it kept from an earlier run is older.
    localStorage.setItem(
      "chat-tabs-run2",
      JSON.stringify({ tabs: ["anna", "otto"], activeTab: read === "anna" ? "otto" : "anna" }),
    )
    answers.rows = [{ ...row, runtime_id: null, saved_name: "joined", is_live: false }]
    await conversations.fetchAll({ force: true })
    const team = { ...TEAM, creatures, id: "run2", graph_id: "run2" }
    vi.spyOn(useInstancesStore(), "fetchOne").mockResolvedValue(team)
    await useTabsStore().createSession({ kind: "resume", sessionName: "joined" })

    const after = useChatStore("run2")
    after.initForInstance(team, { autoReconnect: false })
    expect(after.activeTab).toBe(read)
    expect(localStorage.getItem(draftKeyFor("run2", read))).toBe("half a thought")
  },
)

it("a team whose creatures come back one after the other opens at the one read last", () => {
  const chat = useChatStore("run1")
  const show = (type, ...creatures) =>
    chat.initForInstance(
      { ...TEAM, type, creatures, id: "run1", graph_id: "run1" },
      { autoReconnect: false },
    )
  show("terrarium", ANNA, OTTO)
  chat.openTab("otto")
  const eva = { name: "eva", creature_id: "3" }
  chat.unbindFromInstance()
  show("creature", ANNA)
  expect(chat.activeTab).toBe("anna")
  show("terrarium", ANNA, eva)
  expect(chat.activeTab).toBe("anna")
  // It goes on under another id, or under the one it has.
  const tabs = useTabsStore()
  tabs.openTab({ kind: "attach", id: "attach:run1", target: "run1" })
  const joined = { ...TEAM, creatures: [ANNA, eva, OTTO], id: "run2", graph_id: "run2" }
  followJoined(tabs.byId["attach:run1"], null, joined)
  expect(useChatStore("run2").activeTab).toBe("otto")
  show("terrarium", ANNA, eva, OTTO)
  expect(chat.activeTab).toBe("otto")
})
