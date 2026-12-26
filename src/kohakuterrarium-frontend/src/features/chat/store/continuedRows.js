/**
 * Which rows of the live stream the rows of a fresh history read are, so that the
 * page keeps drawing them where they are when the log takes their place.
 */

/** The row can only have come from the live stream: no record of the log is in it. */
const isLive = (row) => !!row && !row._historyKeys?.length

const lastOf = (rows) => rows.findLastIndex((row) => row && row.role !== "command_result")

const jobsOf = (row) =>
  (row.parts || []).filter((part) => part?.type === "tool" && part.jobId).map((part) => part.jobId)

/** Whether `fresh` holds what `old` shows: true or false where they can tell, else null. */
function sameSaid(old, fresh) {
  if (old.role !== fresh.role) return false
  if (old.role === "user") {
    if (old.eventId && fresh.eventId) return [fresh.eventId, fresh.saidAs].includes(old.eventId)
    return old.content === fresh.content ? null : false
  }
  const jobs = new Set(jobsOf(old))
  const logged = jobsOf(fresh)
  if (!jobs.size || !logged.length) return null
  return logged.some((job) => jobs.has(job))
}

/**
 * The rows of `prev` that rows of `next` go on with under another id, by index in `next`.
 * A row is known by its event or its calls, else by following a row that is known, or by
 * being the last one on both sides.
 */
export function continuedRows(prev, next) {
  const found = new Map()
  const logged = new Set(next.map((row) => row?.id))
  const places = new Map(prev.map((row, at) => [row?.id, at]))
  const open = prev.map((row, at) => (isLive(row) && !logged.has(row.id) ? at : -1))
  const free = new Set(open.filter((at) => at >= 0))
  if (!free.size) return found
  let known = -1
  const take = (index, at) => {
    found.set(index, prev[at])
    free.delete(at)
    known = at
  }
  next.forEach((fresh, index) => {
    if (!fresh) return
    if (places.has(fresh.id)) {
      known = places.get(fresh.id)
      return
    }
    const sure = [...free].find((at) => sameSaid(prev[at], fresh) === true)
    if (sure !== undefined) return take(index, sure)
    const after = known < 0 ? undefined : [...free].find((at) => at > known)
    const between = after === undefined ? [] : prev.slice(known + 1, after)
    if (after === undefined || !between.every((row) => logged.has(row?.id))) return
    if (sameSaid(prev[after], fresh) !== false) take(index, after)
  })
  const [last, end] = [lastOf(next), lastOf(prev)]
  if (last >= 0 && !found.has(last) && free.has(end) && !places.has(next[last]?.id))
    if (sameSaid(prev[end], next[last]) !== false) take(last, end)
  return found
}

/** The parts of `old` after the last one that `fresh` has too, and the longer one of a text both have. */
function keepParts(old, fresh) {
  const known = placesOfParts(fresh.parts || [])
  const places = placesOfParts(old.parts || [])
  known.forEach((place, i) => {
    const before = old.parts?.[places.indexOf(place)]
    const now = fresh.parts[i]
    if (now?.type === "text" && before?.content?.startsWith(now.content || ""))
      fresh.parts[i] = { ...now, content: before.content }
  })
  const last = places.findLastIndex((place) => known.includes(place))
  const rest = (old.parts || []).slice(last + 1)
  if (rest.length) fresh.parts = [...(fresh.parts || []), ...rest]
}

/**
 * `next` with the end of an answer that only `prev` shows: the log was read from the copy of
 * a machine that left or fell silent in the middle of it, and `continued` are the `continuedRows` of both.
 */
export function withCutAnswer(prev, next, continued) {
  const at = lastOf(next)
  const known = at < 0 ? null : (continued.get(at) ?? prev.find((row) => row?.id === next[at].id))
  if (!known) return next
  if (known.role === "assistant" && next[at].role === "assistant") keepParts(known, next[at])
  const shown = new Set(next.map((row) => row?.id))
  const tail = prev
    .slice(prev.indexOf(known) + 1)
    .filter((row) => isLive(row) && row.role === "assistant" && !shown.has(row.id))
  return tail.length ? [...next, ...tail] : next
}

/** Where each part stands in its row: a call by its job, another part by the call before it. */
export function placesOfParts(parts) {
  let call = ""
  const counts = new Map()
  return parts.map((part) => {
    if (part?.type === "tool" && part.jobId) return (call = `job:${part.jobId}`)
    const place = `${call}|${part?.type}`
    counts.set(place, (counts.get(place) || 0) + 1)
    return `${place}|${counts.get(place)}`
  })
}

/** `next`, the rows of a history, with those of `prev` that were sent here and are in no history yet. */
export function withOnTheirWay(prev, next) {
  const sent = prev.filter((row) => row._onItsWay)
  if (!sent.length) return next
  const there = new Set(next.flatMap((row) => [row.eventId, row.saidAs]))
  return [...next, ...sent.filter((row) => !there.has(row.eventId))]
}
