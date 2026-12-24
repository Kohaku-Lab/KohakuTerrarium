/**
 * What a page reads as it begins, asked for once: the open conversations, the projects
 * and the latest saved sessions come from the same look at the session files.
 */

import { sessionAPI } from "@/platform/api/api"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

let start = null

window.addEventListener(SERVER_BACK, () => (start = null))

async function read() {
  try {
    return await sessionAPI.sidebar()
  } catch {
    return null
  }
}

function begin(scope) {
  const mine = { scope, taken: new Set(), answered: false, answer: read() }
  mine.answer.then(() => (mine.answered = true))
  return mine
}

/**
 * The `part` of that answer (`open`, `projects`, `recent`) while the page begins with this
 * host and login; else, later, and when the server has none, what `ask` gives.
 */
export async function fromSidebar(part, ask) {
  const scope = getRuntimeScope()
  if (start?.scope !== scope) start = begin(scope)
  const { taken, answered, answer } = start
  if (answered || taken.has(part)) return ask()
  taken.add(part)
  return (await answer)?.[part] ?? ask()
}
