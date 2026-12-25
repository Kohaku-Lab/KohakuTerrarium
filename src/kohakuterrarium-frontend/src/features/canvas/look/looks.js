/** What the small pictures of pearls are drawn from, read when they come near the screen. */

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"

const MAX_KEPT = 80
const AT_ONCE = 4
const DOC_CHARS = 2400
const MAX_FENCE_CHARS = 20_000

const kept = new Map()

/** The newest version of the listed `pearl`, as `pearlsAPI.version` answers; the last ones are kept. */
export function versionOf(pearl) {
  const key = `${pearl.session}/${pearl.same_as}`
  const known = kept.get(key)
  const scope = { session: pearl.session, creature: pearl.creature, pearl: pearl.pearl_id }
  const asked = known || pearlsAPI.version(scope, pearl.pearl_id, pearl.version_id)
  kept.delete(key)
  kept.set(key, asked)
  if (!known) asked.catch(() => kept.delete(key))
  if (kept.size > MAX_KEPT) kept.delete(kept.keys().next().value)
  return asked
}

let running = 0
const waiting = []

function next() {
  if (running >= AT_ONCE || !waiting.length) return
  running += 1
  waiting.shift()()
}

/** Wait for a turn, as only a few pages start at once; call what it resolves to when done. */
export function takeTurn() {
  return new Promise((resolve) => {
    let isOver = false
    waiting.push(() =>
      resolve(() => {
        if (isOver) return
        isOver = true
        running -= 1
        next()
      }),
    )
    next()
  })
}

/** The beginning of a document: whole lines, and a block of code or a diagram that begins in it whole. */
export function beginningOf(text) {
  if (text.length <= DOC_CHARS) return text
  const end = text.indexOf("\n", DOC_CHARS)
  if (end < 0) return text.slice(0, DOC_CHARS)
  const start = text.slice(0, end)
  const fences = start.match(/^ {0,3}(```+|~~~+)/gm) || []
  if (fences.length % 2 === 0) return start
  const mark = fences.at(-1).trim()
  const close = text.indexOf(`\n${mark}`, end)
  const isNear = close > 0 && close - end < MAX_FENCE_CHARS
  return isNear
    ? text.slice(0, close + mark.length + 1)
    : start.slice(0, start.lastIndexOf(`\n${mark}`))
}
