/** Lets one window of a browser do something that all of them were about to do. */

import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.canvas.saving"
const ME = `${Date.now().toString(36)}${Math.random().toString(36).slice(2)}`
// A window that wrote at the same moment is seen after this.
const SETTLE_MS = 200
// A window that was closed meanwhile holds nothing for longer.
const HELD_MS = 60000

const held = () => {
  const all = Object.entries(readLocalJsonPref(KEY, null) || {})
  return Object.fromEntries(all.filter(([, one]) => Date.now() - one.at < HELD_MS))
}

/** Whether `name` is this window's to do; `release` it afterwards. */
export async function claim(name) {
  const all = held()
  if (all[name] && all[name].by !== ME) return false
  writeLocalJsonPref(KEY, { ...all, [name]: { by: ME, at: Date.now() } })
  await new Promise((resolve) => setTimeout(resolve, SETTLE_MS))
  return held()[name]?.by === ME
}

export function release(name) {
  const { [name]: mine, ...others } = held()
  if (mine?.by === ME) writeLocalJsonPref(KEY, Object.keys(others).length ? others : null)
}
