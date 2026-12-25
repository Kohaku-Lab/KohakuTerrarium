/** The page that connects Claude Code, Codex, agy and others. */

import { useTabsStore } from "@/state/tabs/tabs"

/** What one can do: work as a creature of a team, come into a session, manage the whole KT. */
export const ANSWERS = ["creature", "session", "manage"]

/** Open it, with the answer `start` chosen where the place makes it clear, and `program` unfolded. */
export function openConnect(start = "", program = "") {
  useTabsStore().openTab({ kind: "symbiont", id: "symbiont", start, program })
}

const KEPT = { claude: "claude-code", agy: "agy" }

/** The program that KT's app on a phone keeps itself, by a `command` line that starts it; "" for others. */
export const keptProgram = (command = "") => KEPT[command.split(" ")[0]] || ""
