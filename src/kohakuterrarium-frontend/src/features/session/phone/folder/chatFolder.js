/** What the folder of a phone's chat knows of a creature: its model and its place. */

import { variationGroups } from "@/features/session/model/phone/modelPick"

export { modelOfCreature } from "@/features/session/model/phone/phoneModel"

/** The names of the options of a model that have a field: those it offers, or while its entry is not known those chosen. */
export function variationsShown(entry, selections) {
  const names = entry
    ? variationGroups(entry)
        .filter((group) => group.options.length > 1)
        .map((group) => group.name)
    : Object.keys(selections || {})
  return names.filter((group) => group !== "context")
}

/** Whether the other place a creature works at does not answer. */
export const isCutOff = (creature) => ["lost", "again"].includes(creature?.works_at?.state)

const TROUBLES = ["away", "outage", "stopped", "error"]
const CELLS = 4

/**
 * What the closed folder shows in small, at most four `{ id }` with the ids of the fields they stand
 * for: the faces of those one can change to, who waits for the user and who has news first, then the
 * first fields of what goes on (`fields`), the context among them. In a channel the faces are
 * those of its `members`. The jobs are counted elsewhere.
 */
export function closedSigns({ rows, mine, members, fields }) {
  const ranked = [(row) => row.waits, (row) => row.unread, () => true]
  const rank = (row) => ranked.findIndex((is) => is(row))
  const faces = rows
    .filter((row) =>
      row.kind === "creature" ? row !== mine || row.waits : row !== mine && row.unread,
    )
    .filter((row) => !members || row.kind !== "creature" || members.includes(row.name))
    .filter((row) => rows.length > 1 || row !== mine)
    .sort((one, other) => rank(one) - rank(other))
    .map((row) => ({
      id: `folder-tab-${row.key}`,
      kind: row.kind,
      icon: "i-carbon-hashtag",
      name: row.name,
      look: row.creature?.look || "",
      state: row.mark,
      unread: !!row.unread,
    }))
  const trouble = TROUBLES.includes(mine?.mark)
    ? [{ id: "state", kind: "state", state: mine.mark }]
    : []
  const others = fields.filter(
    ({ id }) => id !== "folder-jobs" && (id !== "folder-asks" || !faces.length),
  )
  const hasRing = others.some(({ id }) => id === "folder-context")
  const seen = [...trouble, ...faces].slice(0, hasRing ? CELLS - 1 : CELLS)
  return [...seen, ...others].slice(0, CELLS)
}
