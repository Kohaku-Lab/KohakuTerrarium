/** What the setup of a Gem edits, and what of it is sent. */

const NAMES = ["Opal", "Jade", "Topaz", "Garnet", "Onyx", "Beryl", "Citrine", "Ruby"]
/** Quiet hours that begin when they end are none. */
export const NO_QUIET = "00:00"
export const QUIET = { quiet_from: "22:00", quiet_to: "08:00" }

/** A gem no Gem is called after yet. */
export function freeName(taken = []) {
  const known = new Set(taken.map((name) => name.toLowerCase()))
  for (let round = 1; ; round += 1) {
    const free = NAMES.map((name) => (round > 1 ? `${name} ${round}` : name)).find(
      (name) => !known.has(name.toLowerCase()),
    )
    if (free) return free
  }
}

export const emptyDraft = (taken) => ({
  name: freeName(taken),
  creature: "",
  model: "",
  look: "",
  purpose: "",
  looks_after: [],
  settings: {
    rhythm: "day",
    slots: [],
    wakes_on: [],
    browser: true,
    computer: "",
    steady_minutes: 60,
    app_notices: true,
    stickers: true,
    compact_at: 200_000,
    ...QUIET,
  },
})

const SETTINGS = [
  "timezone",
  "rhythm",
  "slots",
  "wakes_on",
  "browser",
  "computer",
  "steady_minutes",
  "app_notices",
  "stickers",
  "compact_at",
  "quiet_from",
  "quiet_to",
]

const copy = (value) => (Array.isArray(value) ? [...value] : value)

/** The draft of a Gem that exists. */
export const draftOf = (gem) => ({
  name: gem.name,
  creature: gem.creature,
  model: gem.model,
  look: gem.look || "",
  purpose: gem.purpose,
  looks_after: [...gem.looks_after],
  settings: Object.fromEntries(SETTINGS.map((key) => [key, copy(gem.settings[key])])),
})

export const sameDraft = (a, b) => JSON.stringify(a) === JSON.stringify(b)

export const canSend = (draft) => !!draft.name.trim() && draft.settings.steady_minutes >= 1
