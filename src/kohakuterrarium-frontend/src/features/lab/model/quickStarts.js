/**
 * Quick starts for an empty lab: the configs and recipes the latest saved
 * sessions started from, newest first, each once. Pure.
 */

import { baseName, originNode } from "@/features/history/list/historyRows"

const HOST = "_host"
// The creatures of the tutorial know their lessons only.
const TUTORIAL = /[\\/]practice[\\/]\.tutorial[\\/]/

/**
 * Up to `limit` `{configPath, kind, label}` from the saved sessions (newest first) of
 * the machine `node`. Another machine is offered those of packages of this one too.
 */
export function quickStarts(sessions, limit = 3, node = HOST) {
  const known = (session, path) => {
    const origin = originNode(session) || HOST
    return origin === node || (origin === HOST && path.startsWith("@"))
  }
  const seen = new Set()
  const out = []
  for (const s of sessions || []) {
    const configPath = String(s?.config_path || "").trim()
    if (!configPath || !known(s, configPath) || TUTORIAL.test(configPath) || seen.has(configPath))
      continue
    seen.add(configPath)
    out.push({
      configPath,
      kind: s.config_type === "terrarium" ? "terrarium" : "creature",
      label: baseName(configPath),
    })
    if (out.length >= limit) break
  }
  return out
}
