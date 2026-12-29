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

/** The branch the changes it thought of itself go to; "" without a name. */
export function branchOf(name) {
  const words = name.toLowerCase().split(/\s+/).filter(Boolean)
  return words.length ? `gem/${words.join("-")}` : ""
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
    own_ideas: "branch",
    remembers: false,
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
  "own_ideas",
  "remembers",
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

const pick = (now, before) =>
  Object.fromEntries(Object.entries(now).filter(([key, value]) => !sameDraft(value, before[key])))

/** The fields of the draft `now` that are others in `before`, as a copy; null without any. */
export function changesOf(now, before) {
  const { settings, ...fields } = pick(now, before)
  const changes = { ...fields, ...(settings && { settings: pick(settings, before.settings) }) }
  return Object.keys(changes).length ? JSON.parse(JSON.stringify(changes)) : null
}

/** `draft` with the fields that `changesOf` gave. */
export function withChanges(draft, changes) {
  const { settings, ...fields } = JSON.parse(JSON.stringify(changes || {}))
  return { ...draft, ...fields, settings: { ...draft.settings, ...settings } }
}

export const canSend = (draft) => !!draft.name.trim() && draft.settings.steady_minutes >= 1
