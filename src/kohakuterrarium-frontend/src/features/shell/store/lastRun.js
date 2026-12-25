/**
 * What this browser keeps of a conversation belongs to one run of it: each start gives it
 * a new id. This remembers the last run of each conversation and hands its things over.
 */

import { keepTabs, keptTabs } from "@/features/chat/store/keptTabs"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.sessions.lastRun"
const MOST = 300

/** Remember under which id each running conversation of `rows` is open. */
export function noteRuns(rows) {
  const known = readLocalJsonPref(KEY, null) || {}
  let changed = false
  for (const row of rows) {
    if (!row.is_live || !row.runtime_id || row.part_of) continue
    for (const name of [row.conversation_id, row.saved_name]) {
      if (!name || known[name] === row.runtime_id) continue
      delete known[name]
      known[name] = row.runtime_id
      changed = true
    }
  }
  if (changed) writeLocalJsonPref(KEY, Object.fromEntries(Object.entries(known).slice(-MOST)))
}

/** Give the run `to` what was open and typed in the last run known by one of `names`. */
export async function handOver(names, to) {
  const known = readLocalJsonPref(KEY, null) || {}
  const from = names.map((name) => known[name]).find(Boolean)
  if (!from || from === to) return
  const { moveDrafts } = await import("@/features/session/chat/drafts")
  moveDrafts(from, to)
  // The tab of the last run may still be open and reads its own.
  const tabs = keptTabs(from)
  if (tabs && !keptTabs(to)) keepTabs(to, tabs)
}
