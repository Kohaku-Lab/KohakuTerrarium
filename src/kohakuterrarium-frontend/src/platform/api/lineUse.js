/**
 * How busy and how good the line to the server is, so that what is only loaded ahead does not
 * stand in the way of what the user waits for.
 */

/** The line is free this long after the last answer; on a slow one the next question may be a while in coming. */
const FREE_MS = 300
const FREE_SLOW_MS = 4000
const LOOK_MS = 250
/** Fewer bytes than this in a millisecond (the same as kB a second) make a line slow. */
const SLOW = 150
/** Smaller files say more about the way than about the line. */
const TELLING_BYTES = 20000

let asking = 0
let answeredAt = -Infinity

/** A request goes out; call what this returns once it has ended. */
export function requestBegins() {
  asking++
  let open = true
  return () => {
    if (!open) return
    open = false
    asking--
    answeredAt = performance.now()
  }
}

/** Whether the files of this page came slowly; no when the browser had kept them. */
export function lineIsSlow() {
  const files = performance.getEntriesByType?.("resource") ?? []
  const telling = files.filter((file) => file.transferSize > TELLING_BYTES)
  if (!telling.length) return false
  const best = Math.max(
    ...telling.map((file) => file.transferSize / (file.responseEnd - file.requestStart)),
  )
  return best < SLOW
}

/** Settles once the page has asked its server nothing for a while. */
export async function lineIsFree() {
  const wait = lineIsSlow() ? FREE_SLOW_MS : FREE_MS
  while (asking || performance.now() - answeredAt < wait)
    await new Promise((resolve) => setTimeout(resolve, LOOK_MS))
}
