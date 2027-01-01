/** The creature or recipe the last session was started from, per backend host, user and machine. */

import { readChoices, rememberChoice } from "@/state/newSession/lastWorkdir"

/** `{ kind, configPath }` last started on machine `node`, or null. */
export function lastConfig(node) {
  const saved = readChoices("config")[node]
  return saved && typeof saved.configPath === "string" && saved.configPath ? saved : null
}

/** What was last started on `node` is gone. */
export function forgetConfig(node) {
  rememberChoice("config", node, {})
}

export function rememberConfig(node, { kind, configPath }) {
  rememberChoice("config", node, { kind, configPath })
}
