/**
 * What a page reads as it begins, asked for once: the open conversations, the projects
 * and the latest saved sessions come from the same look at the session files.
 */

import { sessionAPI } from "@/platform/api/api"
import { firstListArrived } from "@/platform/pageVersion/firstList"
import { SERVER_BACK } from "@/platform/pageVersion/pageVersion"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"

/** An answer that came before the page was drawn is taken for this long. */
const FRESH_MS = 2000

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
  const mine = { scope, taken: new Set(), answeredAt: Infinity, answer: read() }
  mine.answer.then(() => {
    mine.answeredAt = Date.now()
    firstListArrived()
  })
  return mine
}

/** Ask before the page is drawn, ahead of what drawing it asks for. */
export function beginSidebar() {
  start = begin(getRuntimeScope())
}

/**
 * The `part` of that answer (`open`, `projects`, `recent`) while the page begins with this
 * host and login; else, later, and when the server has none, what `ask` gives.
 */
export async function fromSidebar(part, ask) {
  const scope = getRuntimeScope()
  if (start?.scope !== scope) start = begin(scope)
  const { taken, answeredAt, answer } = start
  if (Date.now() - answeredAt > FRESH_MS || taken.has(part)) return ask()
  taken.add(part)
  return (await answer)?.[part] ?? ask()
}
