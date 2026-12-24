/** The drive list by assignee, for the pinned Drives view. */

export const UNASSIGNED = "__unassigned"

/** Every record of the store in its order, whatever the filters of the pinned view hide. */
export function allDrives(store) {
  return store.order.map((id) => store.records[id]).filter(Boolean)
}

/**
 * `records` as [{key, name, rows}], one group per assignee: the session's
 * creatures in their order, then assignees that are gone (`names` by id), then the
 * unassigned ones under UNASSIGNED with an empty name.
 */
export function groupDrives(records, creatures = [], names = new Map()) {
  const members = new Map(creatures.map((c, rank) => [c.creature_id, { rank, name: c.name }]))
  const groups = new Map()
  for (const record of records) {
    const key = record.assignee_creature_id || UNASSIGNED
    if (!groups.has(key)) {
      const name = key === UNASSIGNED ? "" : members.get(key)?.name || names.get(key) || key
      groups.set(key, { key, name, rows: [] })
    }
    groups.get(key).rows.push(record)
  }
  const rank = ({ key }) =>
    key === UNASSIGNED ? Number.MAX_SAFE_INTEGER : (members.get(key)?.rank ?? members.size)
  return [...groups.values()].sort((a, b) => rank(a) - rank(b))
}

/** Whether any filter of the pinned view is set. */
export function hasDriveFilters(filters) {
  return !!(filters.status.length || filters.kind.length || filters.assignee || filters.text)
}
