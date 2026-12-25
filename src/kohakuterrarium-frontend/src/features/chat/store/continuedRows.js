/**
 * Which rows of the live stream the rows of a fresh history read are, so that the
 * page keeps drawing them where they are when the log takes their place.
 */

/** The row can only have come from the live stream: no record of the log is in it. */
const isLive = (row) => !!row && !row._historyKeys?.length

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
  const lastOf = (rows) => rows.findLastIndex((row) => row && row.role !== "command_result")
  const [last, end] = [lastOf(next), lastOf(prev)]
  if (last >= 0 && !found.has(last) && free.has(end) && !places.has(next[last]?.id))
    if (sameSaid(prev[end], next[last]) !== false) take(last, end)
  return found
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
