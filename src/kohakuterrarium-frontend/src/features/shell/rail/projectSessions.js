import { historyRow, liveOf } from "@/features/history/list/historyRows"
import { sessionLabel } from "@/features/shell/store/sessionLabels"

const activityTime = (value) => Date.parse(value) || 0

/** What the user marked: nothing, for a caller that shows no marks. */
const NO_MARKS = { isPinned: () => false, isHidden: () => false, showHidden: false }

export function sessionSavedName(row) {
  return row.session?.name || row.open?.saved_name || null
}

/**
 * The sessions of one project; `isAway(name)` tells the ones whose machine is away, and `marks`
 * (`isPinned(name)`, `isHidden(name)`, `showHidden`) which stand first and which are left out.
 */
export function projectRowsFromCache(
  projectId,
  entries,
  conversations,
  isAway = () => false,
  marks = NO_MARKS,
) {
  const entry = entries[projectId]
  const indexed = Object.values(entries).flatMap(({ rows }) => rows)
  return projectSessionRows(
    projectId,
    entry?.rows || [],
    conversations,
    indexed,
    entry?.session_order,
    isAway,
    marks,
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
  if (!rows.length) return { placement: "after" }
  const moved = rows.filter((row) => !row.pinned)
  const index = source.pinned ? moved.length : sessionDropPosition(moved, source)
  return index < moved.length
    ? { key: moved[index].key, placement: "before" }
    : { key: rows[rows.length - 1].key, placement: "after" }
}

/** The saved order with `source` dropped at `anchor`; pinned rows keep the place they had in it. */
export function sessionOrderAtDrop(rows, stored = [], source, anchor, placement) {
  const name = sessionSavedName(source)
  const target = rows.filter((row) => sessionSavedName(row) !== name && !row.pinned)
  const index = sessionDropPosition(target, source, anchor, placement)
  if (index === null) return null
  const names = target.map(sessionSavedName)
  names.splice(index, 0, name)
  const displayed = names.filter(Boolean)
  const visible = new Set(displayed)
  // Keep pinned and not-yet-visible names with their next visible neighbor.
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
 * yet indexed. The pinned ones stand first, by last use; then the live ones, among which a
 * session whose machine is away keeps its place. The sessions a Gem lives in are left out,
 * and those put away unless they run or ask something.
 */
export function projectSessionRows(
  projectId,
  saved,
  conversations,
  indexed = saved,
  order = [],
  isAway = () => false,
  marks = NO_MARKS,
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
    const hidden = marks.isHidden(session.name)
    if (hidden && !marks.showHidden && !open?.is_live && !session.questions?.length) continue

    rows.push({
      key: session.name,
      session,
      open,
      live: Boolean(open?.is_live),
      pinned: marks.isPinned(session.name),
      hidden,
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
      pinned: marks.isPinned(open.saved_name),
      hidden: marks.isHidden(open.saved_name),
      label: sessionLabel(open) || open.config_name,
      activity: activityTime(open.last_active),
    })
  }

  const positions = new Map(order.map((name, index) => [name, index]))
  const position = (row) => positions.get(sessionSavedName(row)) ?? -1
  const first = (row) => Number(row.live || Boolean(isAway(sessionSavedName(row))))
  return rows.sort(
    (a, b) =>
      Number(b.pinned) - Number(a.pinned) ||
      (a.pinned ? 0 : first(b) - first(a) || position(a) - position(b)) ||
      b.activity - a.activity,
  )
}
