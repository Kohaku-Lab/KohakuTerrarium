/** The creature or recipe the last session was started from, per backend host, user and machine. */

import { readChoices, rememberChoice } from "@/components/shell/newSession/lastWorkdir"

/** `{ kind, configPath }` last started on machine `node`, or null. */
export function lastConfig(node) {
  const saved = readChoices("config")[node]
  return saved && typeof saved.configPath === "string" && saved.configPath ? saved : null
}

export function rememberConfig(node, { kind, configPath }) {
  rememberChoice("config", node, { kind, configPath })
}
