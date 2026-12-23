/** The models last switched to or from, newest first, each once with its last variations. */

import { parseSelector } from "@/features/session/model/phone/modelPick"
import { accountKey } from "@/platform/hosts/accountKey"
import { getHybridPrefSync, setHybridPref } from "@/platform/prefs/uiPrefs"

const KEPT = 6
const prefKey = () => accountKey("kt.models.recent")

function baseOf(selector) {
  const { provider, name } = parseSelector(selector)
  return name && `${provider}/${name}`
}

/** `selectors` without empty ones and without a model named before. */
export function eachModelOnce(selectors) {
  const seen = new Set()
  return selectors.filter((selector) => {
    const base = typeof selector === "string" ? baseOf(selector) : ""
    if (!base || seen.has(base)) return false
    return seen.add(base)
  })
}

export function recentModels() {
  const saved = getHybridPrefSync(prefKey(), null, { json: true })
  return Array.isArray(saved) ? eachModelOnce(saved) : []
}

/** Best effort: a full or blocked browser storage leaves the old list. */
export function rememberModels(selectors) {
  try {
    const list = eachModelOnce([...selectors, ...recentModels()]).slice(0, KEPT)
    setHybridPref(prefKey(), list, { json: true })
  } catch {
    /* the list stays as it was */
  }
}
