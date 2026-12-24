import { historyRow, liveOf } from "@/features/history/list/historyRows"
import { sessionLabel } from "@/features/shell/store/sessionLabels"

const activityTime = (value) => Date.parse(value) || 0

export function sessionSavedName(row) {
  return row.session?.name || row.open?.saved_name || null
}

/** The sessions of one project; `isAway(name)` tells the ones whose machine is away. */
export function projectRowsFromCache(projectId, entries, conversations, isAway = () => false) {
  const entry = entries[projectId]
  const indexed = Object.values(entries).flatMap(({ rows }) => rows)
  return projectSessionRows(
    projectId,
    entry?.rows || [],
    conversations,
    indexed,
    entry?.session_order,
    isAway,
  )
}

function sessionDropPosition(target, source, anchor, placement) {
  const anchorName = anchor && sessionSavedName(anchor)
  const at = anchor
    ? target.findIndex(
        (row) => row.key === anchor.key || (anchorName && sessionSavedName(row) === anchorName),
      )
    : target.findIndex((row) => row.live === source.live)
  if (anchor && at < 0) return null
  const index = at < 0 ? (source.live ? 0 : target.length) : at + Number(placement === "after")
  return index
}

export function sessionDropAnchor(rows, source) {
  const index = sessionDropPosition(rows, source)
  if (!rows.length) return { placement: "after" }
  return index < rows.length
    ? { key: rows[index].key, placement: "before" }
    : { key: rows[rows.length - 1].key, placement: "after" }
}

export function sessionOrderAtDrop(rows, stored = [], source, anchor, placement) {
  const name = sessionSavedName(source)
  const target = rows.filter((row) => sessionSavedName(row) !== name)
  const index = sessionDropPosition(target, source, anchor, placement)
  if (index === null) return null
  const names = target.map(sessionSavedName)
  names.splice(index, 0, name)
  const displayed = names.filter(Boolean)
  const visible = new Set(displayed)
  // Keep not-yet-visible names with their next visible neighbor.
  const unseen = new Map()
  let skipped = []
  for (const savedName of stored) {
    if (visible.has(savedName)) {
      unseen.set(savedName, skipped)
      skipped = []
    } else {
      skipped.push(savedName)
    }
  }
  return displayed
    .flatMap((savedName) => [...(unseen.get(savedName) || []), savedName])
    .concat(skipped)
}

/**
 * Merge indexed sessions with open conversations, including live sessions not
 * yet indexed. A session whose machine is away keeps its place among the live
 * ones; the sessions a Gem lives in are left out.
 */
export function projectSessionRows(
  projectId,
  saved,
  conversations,
  indexed = saved,
  order = [],
  isAway = () => false,
) {
  const byName = new Map()
  const byId = new Map()

  for (const open of conversations) {
    if (open.saved_name) byName.set(open.saved_name, open)
    if (open.conversation_id) byId.set(open.conversation_id, open)
  }

  const seen = new Set()
  const rows = []

  for (const session of saved) {
    if (session.kept_by) continue
    const open = liveOf(session, byName) ?? byId.get(session.conversation_id)

    if (open?.is_live) {
      if (open.pwd_change_pending && open.project?.id && open.project.id !== projectId) continue
      if (seen.has(open.id)) continue
      seen.add(open.id)
    }

    rows.push({
      key: session.name,
      session,
      open,
      live: Boolean(open?.is_live),
      label: historyRow(session).label,
      activity: Math.max(activityTime(open?.last_active), activityTime(session.last_active)),
    })
  }

  const indexedNames = new Set(
    indexed.flatMap(({ name, parts }) => [name, ...(parts || []).map((part) => part.name)]),
  )
  const indexedIds = new Set(indexed.map((session) => session.conversation_id).filter(Boolean))
  for (const open of conversations) {
    if (
      !open.is_live ||
      open.project?.id !== projectId ||
      seen.has(open.id) ||
      (!open.pwd_change_pending &&
        (indexedNames.has(open.saved_name) || indexedIds.has(open.conversation_id)))
    )
      continue

    rows.push({
      key: open.saved_name || `live:${open.id}`,
      open,
      live: true,
      label: sessionLabel(open) || open.config_name,
      activity: activityTime(open.last_active),
    })
  }

  const positions = new Map(order.map((name, index) => [name, index]))
  const position = (row) => positions.get(sessionSavedName(row)) ?? -1
  const first = (row) => Number(row.live || Boolean(isAway(sessionSavedName(row))))
  return rows.sort(
    (a, b) => first(b) - first(a) || position(a) - position(b) || b.activity - a.activity,
  )
}
