/**
 * What this browser keeps of a conversation belongs to one run of it: each start gives it
 * a new id. This remembers the last run of each conversation and hands its things over.
 */

import { keepTabs, keptTabs } from "@/state/sessions/keptConversations"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.sessions.lastRun"
const MOST = 300
const movers = []

/** `move(from, to)` hands over what another part of the page keeps under the id of a run. */
export const alsoHandOver = (move) => void movers.push(move)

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

/** The id of the last run known by one of `names`, or undefined. */
export function lastRunOf(names) {
  const known = readLocalJsonPref(KEY, null) || {}
  return names.map((name) => known[name]).find(Boolean)
}

/** Give the run `to` what was open and typed in the run `from`. */
export async function handOver(from, to) {
  if (!from || from === to) return
  await Promise.all(movers.map((move) => move(from, to)))
  // The tab of the last run may still be open and reads its own.
  const tabs = keptTabs(from)
  if (tabs) keepTabs(to, tabs)
}
