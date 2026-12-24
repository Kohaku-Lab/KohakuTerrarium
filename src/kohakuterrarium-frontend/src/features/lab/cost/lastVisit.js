/** When the user was last here before this visit, as far as this browser saw. */

const HERE = "kt.lab.here"
const SINCE = "kt.lab.visitSince"
const HOUR = 3600000
/** Away for longer than this, coming back is a new visit. */
export const AWAY_MS = 3 * HOUR
export const STAMP_MS = 60000

const read = (key) => Number(localStorage.getItem(key)) || 0

function startOfDay(now) {
  const day = new Date(now)
  day.setHours(0, 0, 0, 0)
  return day.getTime()
}

/** Note that the page is looked at now, and give the end of the visit before this one, in ms; the start of today where none is known. */
export function lastVisit(now = Date.now()) {
  const here = read(HERE)
  if (!here) localStorage.setItem(SINCE, startOfDay(now))
  else if (now - here > AWAY_MS) localStorage.setItem(SINCE, here)
  localStorage.setItem(HERE, now)
  return read(SINCE) || startOfDay(now)
}
