/**
 * What a figure without movement shows: one picture for what happens, which stays until
 * something else happens. At work the picture of the quiet loop and that of the strong one
 * take turns, one for each piece of work; one that finished long work is glad until the next
 * thing happens.
 */

// Work of at least this long is something to be glad about.
const LONG_WORK = 20_000

/** The frame `name` of `stills` ("loop/number", counted from 1) as `{name, frame}`; the first of the loop `name` where the table says nothing. */
export function stillIn(loops, stills, name) {
  const [loop, number] = (stills?.[name] || `${name}/1`).split("/")
  return loops[loop] ? { name: loop, frame: number - 1 } : null
}

/** `loops`, `acts` and `stills` of a look. */
export function createStills({ loops, acts = {}, stills }) {
  const turns = {}
  let situation = ""
  let began = 0
  let shown = null

  /** Those of `pictures` that there are, one after the other for each `why`. */
  function next(why, pictures) {
    const there = pictures.filter((one) => one !== undefined)
    turns[why] = (turns[why] ?? -1) + 1
    return there[turns[why] % there.length] || null
  }
  const loop = (name) => stillIn(loops, stills, name) || undefined
  const moody = (mood) =>
    Object.keys(acts)
      .filter((id) => loops[id] && acts[id].mood === mood)
      .map((name) => ({ name, frame: 0 }))

  function pick(done) {
    if (situation === "busy") return next("busy", [loop("work"), loop("busy")])
    if (situation === "wait") return loop("wait") || null
    if (situation === "sleep") return loop("sleep") || null
    if (situation === "fail") return next("fail", moody("sorry"))
    return done ? next("glad", moody("glad")) : next("idle", [null, loop("idle")])
  }

  return {
    /**
     * What to show from `now` on while `happens` (a word of `situationOf`) lasts, as
     * `{name, frame}`, null for the leaning picture. `holds`: what it shows by its own will while
     * nothing happens; `finished`: whether work that ends now is done.
     */
    at(now, happens, { holds = "", finished = true } = {}) {
      if (happens !== situation) {
        const worked = situation === "busy" ? now - began : 0
        if (happens === "busy") began ||= now
        else if (happens !== "wait") began = 0
        situation = happens
        shown = pick(finished && worked >= LONG_WORK)
      }
      return (situation === "idle" && holds && loop(holds)) || shown
    },
  }
}
