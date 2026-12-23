/** What the setup of a Gem edits, and what of it is sent. */

export const emptyDraft = (t) => ({
  name: "Gem",
  creature: "",
  model: "",
  purpose: t("gems.setup.purposeStart"),
  looks_after: [],
  settings: { rhythm: "day", slots: [], own_ideas: "branch", steady_minutes: 60 },
})

const SETTINGS = ["rhythm", "slots", "own_ideas", "steady_minutes"]

const copy = (value) => (Array.isArray(value) ? [...value] : value)

/** The draft of a Gem that exists. */
export const draftOf = (gem) => ({
  name: gem.name,
  creature: gem.creature,
  model: gem.model,
  purpose: gem.purpose,
  looks_after: [...gem.looks_after],
  settings: Object.fromEntries(SETTINGS.map((key) => [key, copy(gem.settings[key])])),
})

export const sameDraft = (a, b) => JSON.stringify(a) === JSON.stringify(b)

export const canSend = (draft) => !!draft.name.trim() && draft.settings.steady_minutes >= 1
