/** What a row of the History list on a touch screen shows, taken from a `historyRow` with its running conversation as `live`. Pure functions. */

import { groupByProject, whenLabel } from "@/features/history/list/historyRows"
import { CLOCK, dateText } from "@/platform/time/dateText"

const DAY_MS = 86400000

/** The moment a list sorted by `sort` goes by. */
export const momentOf = (row, sort) => (sort === "created_at" ? row.createdAt : row.lastActive)

/** Days from the day of `value` to today, or null without a readable date. */
function daysAgo(value, now) {
  const date = new Date(value || NaN)
  if (Number.isNaN(date.getTime())) return null
  const startOf = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime()
  return Math.max(0, Math.round((startOf(now) - startOf(date)) / DAY_MS))
}

/** The time for today and yesterday, else the date, with its year when that is another one. */
export function timeUnderDay(value, now = new Date()) {
  const days = daysAgo(value, now)
  if (days === null) return ""
  const date = new Date(value)
  if (days < 2) return dateText(date, CLOCK)
  const year = date.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }
  return dateText(date, { month: "short", day: "numeric", ...year })
}

/**
 * Rows under Today, Yesterday and Earlier, in their order: `[{ id, title, rows }]`; all under
 * one heading when they are sorted by how well they fit a search. With
 * `pinnedFirst` the pinned ones that `rows` begins with stand under their own.
 */
export function daySections(rows, sort, t, now = new Date(), pinnedFirst = false) {
  if (sort === "relevance") {
    const best = rows.map((row) => ({ row, when: whenLabel(row.lastActive, t, now) }))
    return best.length ? [{ id: "best", title: t("history.bestMatch"), rows: best }] : []
  }
  const names = {
    today: "history.today",
    yesterday: "sessions.yesterday",
    earlier: "history.earlier",
  }
  const found = new Map()
  const rest = rows.findIndex((row) => !row.pinned)
  const pinned = !pinnedFirst ? 0 : rest < 0 ? rows.length : rest
  if (pinned) {
    const first = rows.slice(0, pinned)
    const under = first.map((row) => ({ row, when: whenLabel(momentOf(row, sort), t, now) }))
    found.set("pinned", { id: "pinned", title: t("marks.pinned"), rows: under })
  }
  for (const row of rows.slice(pinned)) {
    const days = daysAgo(momentOf(row, sort), now)
    const id = days === 0 ? "today" : days === 1 ? "yesterday" : "earlier"
    if (!found.has(id)) found.set(id, { id, title: t(names[id]), rows: [] })
    found.get(id).rows.push({ row, when: timeUnderDay(momentOf(row, sort), now) })
  }
  return [...found.values()]
}

/** Rows under the names of their projects; each `size` rows stand for themselves, so rows read later never go in further up. */
export function projectSections(rows, sort, t, size, now = new Date()) {
  const sections = []
  for (let from = 0; from < rows.length; from += size) {
    for (const group of groupByProject(rows.slice(from, from + size))) {
      sections.push({
        id: `${from}:${group.id}`,
        title: group.id ? group.name || group.id : t("lab.history.noProject"),
        rows: group.rows.map((row) => ({ row, when: whenLabel(momentOf(row, sort), t, now) })),
      })
    }
  }
  return sections
}

function creatureStatus({ turn, paused }) {
  if (turn?.state === "running") return "busy"
  if (turn?.state === "failed") return "error"
  return paused ? "paused" : "idle"
}

/** The creatures of a session as `SessionJar` draws them. */
export function creaturesOf(row) {
  if (row.live?.creatures?.length) {
    return row.live.creatures.map((creature) => ({
      id: creature.creature_id,
      name: creature.name,
      status: creatureStatus(creature),
    }))
  }
  const status = row.live ? "idle" : row.status === "away" ? "away" : "stopped"
  return row.agentNames.map((name) => ({ id: name, name, status }))
}

const FAILED = { id: "failed", text: "history.failed", dot: "bg-coral", words: "text-coral" }

/**
 * Where a session stands, or null when there is nothing to say: the text key,
 * the full colour of its dot (or an icon instead) and the class of its words. Without a
 * key `statusText` has the words.
 */
export function standingOf(row) {
  if (row.live || row.status === "running") {
    if (row.failed) return FAILED
    return {
      id: "running",
      text: "lab.rail.running",
      dot: "bg-aquamarine",
      words: "text-aquamarine-shadow dark:text-aquamarine-light",
    }
  }
  if (row.status === "crashed" || row.status === "shutdown") {
    return {
      id: row.status,
      text: row.notBack?.length ? "machine.notBack" : "history.interrupted",
      dot: "bg-amber",
      words: "text-amber-shadow dark:text-amber-light",
    }
  }
  if (row.status === "elsewhere") {
    return {
      id: "elsewhere",
      dot: "bg-aquamarine",
      words: "text-aquamarine-shadow dark:text-aquamarine-light",
    }
  }
  if (row.status === "coming") {
    return { id: "coming", text: "lab.history.status.coming", dot: "bg-warm-400", words: "" }
  }
  if (row.status === "elsewhere") {
    return { id: "elsewhere", text: "lab.history.status.elsewhere", dot: "bg-warm-400", words: "" }
  }
  if (row.status === "away") {
    return {
      id: "away",
      text: "lab.history.status.away",
      icon: "i-carbon-cloud-offline",
      words: "",
    }
  }
  return row.failed ? FAILED : null
}
