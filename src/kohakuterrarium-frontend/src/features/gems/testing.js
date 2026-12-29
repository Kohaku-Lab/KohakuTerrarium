/** Stand-ins the tests of Gems share. */

import { vi } from "vitest"

/** A row of a Gem as the server gives it. */
export const gemRow = (values = {}) => ({
  id: "ruby",
  name: "Ruby",
  creature: "",
  model: "",
  purpose: "Look after it.",
  looks_after: [],
  settings: {
    rhythm: "day",
    slots: [],
    wakes_on: [],
    own_ideas: "branch",
    remembers: false,
    browser: true,
    computer: "",
    steady_minutes: 60,
    app_notices: true,
    stickers: true,
    compact_at: 200_000,
    quiet_from: "22:00",
    quiet_to: "08:00",
  },
  state: "waiting",
  next_wake: { at: Date.now() / 1000 + 60, why: { kind: "look", text: "" } },
  failures: 0,
  error: "",
  unopened_results: 0,
  ringing: [],
  ...values,
})

/** Every request of `gemsAPI`, answered with nothing. */
export function fakeGemsAPI() {
  const empty = async () => []
  return {
    list: vi.fn(empty),
    options: vi.fn(async () => ({
      everywhere: true,
      git: true,
      rhythms: [
        { id: "patrol", slots: ["09:00", "15:00", "21:00"] },
        { id: "day", slots: ["09:00", "21:00"] },
        { id: "steady", slots: ["09:00", "21:00"] },
      ],
    })),
    memoryModel: vi.fn(async () => ({ model: "openai/gpt-6-luna", why: "small" })),
    month: vi.fn(async () => ({
      measured: false,
      rhythms: Object.fromEntries(
        ["patrol", "day", "steady"].map((id) => [id, { tokens: 17e6, usd: "22" }]),
      ),
    })),
    get: vi.fn(async () => gemRow()),
    create: vi.fn(async (values) => gemRow({ ...values, id: "new" })),
    change: vi.fn(async (id, values) => gemRow({ ...values, id })),
    remove: vi.fn(async () => null),
    open: vi.fn(async () => ({ session_id: "g1", creature_id: "c1" })),
    wake: vi.fn(async () => gemRow({ state: "working" })),
    rest: vi.fn(async () => gemRow({ state: "resting" })),
    diary: vi.fn(async () => ({ entries: [], more: false })),
    used: vi.fn(async () => ({ days: 7, tokens: 0 })),
    work: vi.fn(empty),
    addWork: vi.fn(async () => null),
    changeWork: vi.fn(async () => null),
    removeWork: vi.fn(async () => null),
    results: vi.fn(empty),
    opened: vi.fn(async () => null),
    chat: vi.fn(async () => ({ apps: [], links: [] })),
    addBot: vi.fn(async () => null),
    checkBot: vi.fn(async () => null),
    removeBot: vi.fn(async () => null),
    changePlace: vi.fn(async () => null),
    removePlace: vi.fn(async () => null),
  }
}
