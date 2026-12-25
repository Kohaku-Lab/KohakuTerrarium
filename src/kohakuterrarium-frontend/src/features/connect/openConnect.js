/** The page that connects Claude Code, Codex, agy and others. */

import { useTabsStore } from "@/features/shell/tabs/store/tabs"

/** What one can do: work as a creature of a team, come into a session, manage the whole KT. */
export const ANSWERS = ["creature", "session", "manage"]

/** Open it, with the answer `start` chosen where the place makes it clear. */
export function openConnect(start = "") {
  useTabsStore().openTab({ kind: "symbiont", id: "symbiont", start })
}
