/**
 * Where the open tabs are kept, for each server: for this window, so that a second
 * one does not take its place, and for the next window that opens.
 */

import { activeHostNow } from "@/platform/hosts/hosts"
import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.tabs.state"

function keyHere() {
  const host = activeHostNow()
  return host ? `${KEY}.${host}` : KEY
}

// Set once the page goes over to another server or account: its tabs are not those.
let left = false
export const leaveTabs = () => (left = true)

/** The tabs this window had, else those of the window that changed its own last. */
export function readKeptTabs() {
  try {
    const own = JSON.parse(sessionStorage.getItem(keyHere()))
    if (own) return own
  } catch {
    /* this window kept nothing that can be read */
  }
  const kept = readLocalJsonPref(keyHere(), null)
  if (kept || keyHere() === KEY) return kept
  // Up to 2.2.7 there was one place for all servers, with no name in it.
  const old = readLocalJsonPref(KEY, null)
  return old && !("server" in old) ? old : null
}

export function keepTabs(tabs) {
  if (left) return
  const snapshot = { ...tabs, server: activeHostNow() || "" }
  try {
    sessionStorage.setItem(keyHere(), JSON.stringify(snapshot))
  } catch {
    /* the next window still finds them below */
  }
  writeLocalJsonPref(keyHere(), snapshot)
}

/** Forget the tabs of this server: somebody else uses it now. */
export function forgetTabs() {
  leaveTabs()
  try {
    sessionStorage.removeItem(keyHere())
  } catch {
    /* nothing was kept */
  }
  writeLocalJsonPref(keyHere(), null)
}
