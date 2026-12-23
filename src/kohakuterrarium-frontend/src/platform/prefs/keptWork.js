/**
 * Work the user has not saved yet, kept on this device so that a reload shows it
 * again. One key holds the entries of one place, by name, the newest last; every
 * change reads them anew, so two windows of one session keep each other's work.
 */

import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

/** The entries kept under `key` that pass `isValid`. */
export function readKept(key, isValid) {
  const entries = Object.entries(readLocalJsonPref(key, null) || {})
  return Object.fromEntries(entries.filter(([, entry]) => isValid(entry)))
}

/** Keep `entry` as `name`, `null` drops it; false when this device has no room for it. */
export function keepWork(key, name, entry) {
  const { [name]: before, ...others } = readLocalJsonPref(key, null) || {}
  if (!before && !entry) return true
  const all = entry ? { ...others, [name]: entry } : others
  try {
    writeLocalJsonPref(key, Object.keys(all).length ? all : null)
    return true
  } catch {
    return false
  }
}
