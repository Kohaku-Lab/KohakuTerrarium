import { createPinia, setActivePinia } from "pinia"
import { beforeEach, expect, it, vi } from "vitest"

const answers = vi.hoisted(() => ({ rows: [], session: null }))
vi.mock("@/platform/api/api", async (original) => {
  const real = await original()
  return {
    ...real,
    sessionAPI: {
      ...real.sessionAPI,
      listOpen: async () => answers.rows,
      resume: async () => ({ instance_id: "run2", session_name: "team" }),
    },
  }
})
vi.mock("@/features/shell/newSession/workdirPrompt", () => ({
  prepareWorkspaceResume: async () => ({ action: "resume" }),
}))

import { useChatStore } from "@/features/chat/store/chat"
import { draftKeyFor } from "@/features/session/chat/drafts"
import { useConversationsStore } from "@/features/shell/store/conversations"
import { useInstancesStore } from "@/features/shell/store/instances"
import { registerTabKind } from "@/features/shell/tabs/store/tabKindRegistry"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

const TEAM = {
  type: "terrarium",
  creatures: [
    { name: "anna", creature_id: "1", is_lead: true },
    { name: "otto", creature_id: "2" },
  ],
  channels: [],
}

beforeEach(() => {
  localStorage.clear()
  setActivePinia(createPinia())
  registerTabKind({ kind: "attach", component: { template: "<div />" } })
})

it("a team that was ended goes on at the creature read last, with what was typed", async () => {
  const conversations = useConversationsStore()
  const row = { id: "c", conversation_id: "c", config_name: "team" }
  answers.rows = [{ ...row, runtime_id: "run1", saved_name: "first", is_live: true }]
  await conversations.fetchAll()
  const before = useChatStore("run1")
  before.initForInstance({ ...TEAM, id: "run1", graph_id: "run1" }, { autoReconnect: false })
  expect(before.activeTab).toBe("anna")
  before.openTab("otto")
  localStorage.setItem(draftKeyFor("run1", "otto"), "half a thought")

  // Ended and its tab closed; the team is saved under another file name.
  answers.rows = [{ ...row, runtime_id: null, saved_name: "joined", is_live: false }]
  await conversations.fetchAll({ force: true })
  const team = { ...TEAM, id: "run2", graph_id: "run2" }
  vi.spyOn(useInstancesStore(), "fetchOne").mockResolvedValue(team)
  await useTabsStore().createSession({ kind: "resume", sessionName: "joined" })

  const after = useChatStore("run2")
  after.initForInstance(team, { autoReconnect: false })
  expect(after.activeTab).toBe("otto")
  expect(localStorage.getItem(draftKeyFor("run2", "otto"))).toBe("half a thought")
})
