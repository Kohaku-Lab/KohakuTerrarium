import { createPinia, getActivePinia, setActivePinia } from "pinia"
import { afterEach, beforeEach, expect, vi } from "vitest"

import { useChatStore } from "@/features/chat/store/chat"
import { terrariumAPI } from "@/platform/api/api"

/** A store of its own for every test of a file, and nothing left of it after. */
export function useFreshChat() {
  beforeEach(() => {
    setActivePinia(createPinia())
    localStorage.clear()
    // A test answers `getHistory`; a load that it did not answer is refused.
    vi.spyOn(terrariumAPI, "getHistoryPage").mockImplementation(async (id, tab) => {
      if (!vi.isMockFunction(terrariumAPI.getHistory)) throw new Error("no history in this test")
      return terrariumAPI.getHistory(id, tab)
    })
  })
  afterEach(() => {
    for (const store of getActivePinia()._s.values()) store._cleanup?.()
    vi.useRealTimers()
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })
}

/** The chat of a session with the creature `main`, its tab open. */
export function openChat(state = {}) {
  const chat = useChatStore()
  return Object.assign(chat, {
    _instanceId: "g1",
    _instanceGraphId: "g1",
    tabs: ["main"],
    activeTab: "main",
    messagesByTab: { main: [] },
    ...state,
  })
}

/** Give the chat an open line; returns what is sent on it, as objects. */
export function listen(chat, readyState = WebSocket.OPEN) {
  const sent = []
  chat._ws = { readyState, send: (frame) => sent.push(JSON.parse(frame)), close() {} }
  return sent
}

/** Every read of the history gets this record. */
export const answerHistory = (events, more = {}) =>
  vi.spyOn(terrariumAPI, "getHistory").mockResolvedValue({ events, ...more })

/** Reads of the history wait until the test answers them, by their number. */
export function holdHistory() {
  const asked = []
  vi.spyOn(terrariumAPI, "getHistory").mockImplementation(
    () => new Promise((resolve) => asked.push(resolve)),
  )
  return async (number = 0) => {
    await vi.waitFor(() => expect(asked.length).toBeGreaterThan(number))
    return (events, more = {}) => asked[number]({ events, ...more })
  }
}

/** The events of one turn: what was said, and the answer when there is one. */
export function turn(from, said, answer, { turn_index = 1, branch_id = 1, path } = {}) {
  const at = { turn_index, branch_id, ...(path ? { parent_branch_path: path } : {}) }
  const rows = [{ type: "user_input", content: said }]
  if (answer) {
    rows.push({ type: "processing_start" }, { type: "text_chunk", content: answer })
    rows.push({ type: "processing_end" })
  }
  return rows.map((row, i) => ({ ...row, event_id: from + i, ...at }))
}

/** What each row says: its text, or the role of one without any. */
export const words = (rows) =>
  rows.map((row) =>
    row.parts ? row.parts.map((part) => part.content ?? part.name).join("") : row.content,
  )

export const roles = (rows) => rows.map((row) => row.role)
