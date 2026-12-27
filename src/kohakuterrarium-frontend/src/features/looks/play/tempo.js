/**
 * When a figure plays what. A run begins with the strong loop, goes on with the
 * quiet one and shows the strong one now and then. In the quiet one the hands go on
 * and rest, and the little event of the loop happens only sometimes.
 *
 * An idle creature stands still for long and does something of its own now and then,
 * never the same twice in a row: its loop, one of its acts, or a small move of its
 * nature. It is glad when long work is done and nods when it was short; after a
 * failure it is sorry. One that waits calls at once and each time later. One that
 * sleeps breathes slowly. An idle one that is greeted moves soon. What it holds by its
 * own will it shows all the time while nothing happens.
 *
 * All times are ms on one clock that the caller reads.
 */

import { MOVES, breathAt, breathBegins, breathGoesOn } from "./moves.js"

const SECOND = 1000
const STRONG_AGAIN = [20 * SECOND, 40 * SECOND]
// A look without a quiet loop shows the strong one more often.
const STRONG_ALONE = [2 * SECOND, 5 * SECOND]
// How often the event of the quiet loop happens, and how long her hands may rest.
const EVENT_AGAIN = [8 * SECOND, 18 * SECOND]
const HANDS_REST = [0.8 * SECOND, 3 * SECOND]
const RESTS = 0.35
const IDLE_REST = [15 * SECOND, 40 * SECOND]
const CALL_AGAIN = 20 * SECOND
const SLEEP_SPEED = 0.7
// What is left of a loop is played to its end when it is shorter than this.
const SOON = SECOND
// Work that stops for less than this goes on.
const PAUSE = 400
// Work of at least this long is something to be glad about.
const LONG_WORK = 20 * SECOND
// How long an act of one picture is shown, in breaths.
const BREATHS = 3
// What answers a greeting or an event begins within this time or not at all.
const GREETING = 4 * SECOND
const EVENT = 8 * SECOND
// One that wakes up stands still for this long before it answers.
const WAKES = 600
// How often one without a place asks for it again.
const TURN = SECOND
// When nothing is due.
const LATER = 30 * SECOND

const timesOf = (steps) => steps.reduce((sum, { ms }) => sum + ms, 0)

/**
 * `loops` by name as `{ms: [...]}`, with `again: [last, first]` when after the frame `last`
 * the hands may go on with `first`; one of a single frame is an act, which breathes.
 * `acts` say of each such act its `mood`: "glad", "sorry" or "idle". `nature` are the
 * moves she makes when idle; `breath` are the ms of a breath while she does nothing else,
 * which needs no place, 0 for none. `ready(name)` says whether the picture of a loop is here;
 * `may(name, greeted)` asks for a place among those that move at once and `done()`
 * gives it back; `greets` are the loops that answer a greeting.
 */
export function createTempo(
  loops,
  {
    acts = {},
    nature = [],
    breath = 0,
    random = Math.random,
    ready = () => true,
    may = () => true,
    done = () => {},
    greets = ["idle", "work", "busy"],
  } = {},
) {
  const between = ([from, to]) => from + random() * (to - from)
  const one = (names) => names[Math.floor(random() * names.length)]
  const withMood = (mood) => Object.keys(acts).filter((id) => loops[id] && acts[id].mood === mood)
  const has = (name) => !!loops[name] && ready(name)
  const drawn = (name) => loops[name]?.ms.length > 1

  let situation = ""
  let playing = null
  let rest = 0
  let strong = 0
  let calls = 0
  let quiet = 0
  // What it answers a greeting or an event with, from which time until which.
  let answer = null
  let last = ""
  let refused = false
  let event = 0
  // Whether her hands stand at the frame from where they may go on.
  let working = false
  let rested = false
  let began = 0
  let held = ""

  // Two who stand side by side do not breathe as one.
  const early = breath && breathBegins(random(), breath)
  /** What is shown of `action`, or of the still picture, by one who only breathes. */
  const resting = (now, action = "") =>
    action || breath
      ? { action, move: "", frame: 0, pose: breath ? breathAt(now + early, breath) : "" }
      : null
  const sleeps = () => situation === "sleep" || (situation === "idle" && held === "sleep")
  const still = (move) => MOVES[move].map(([pose, ms]) => ({ frame: 0, ms, pose }))
  const breathing = (times) => Array.from({ length: times }, () => still("breath")).flat()

  function framesOf(name, now, whole) {
    const { ms, again } = loops[name]
    const part = (from, to) =>
      ms.slice(from, to).map((lasting, at) => ({ frame: from + at, ms: lasting, pose: "" }))
    if (name !== "work" || !again || whole) return part(0, ms.length)
    const [end, first] = again
    const back = () => part(0, end + 1)
    if (!working) {
      event = now + between(EVENT_AGAIN)
      return back()
    }
    if (now >= event) {
      event = now + between(EVENT_AGAIN)
      return [...part(end + 1, ms.length), ...back()]
    }
    rested = !rested && random() < RESTS
    if (rested) return [{ frame: end, ms: between(HANDS_REST), pose: "" }]
    return first > end ? [...part(first, ms.length), ...back()] : part(first, end + 1)
  }

  /** The steps of `{name, move, holds}` from now on, as `{frame, ms, pose}`. */
  function stepsOf({ name, move, holds }, now) {
    if (drawn(name)) return framesOf(name, now, !!answer)
    if (!name) return still(move)
    if (situation === "busy") return still("busy")
    if (situation === "wait") return still("call")
    if (name === "sleep") return still("sleep")
    if (holds) return breathing(1)
    return [...(move ? still(move) : []), ...breathing(BREATHS)]
  }

  /** What an idle one does next by itself, another thing than the last. */
  function ofItsOwn() {
    const all = [
      ...(has("idle") ? ["idle"] : []),
      ...withMood("idle"),
      ...nature.map((move) => `~${move}`),
    ]
    const others = all.filter((id) => id !== last)
    const id = one(others.length ? others : all)
    if (!id) return null
    return id[0] === "~" ? { name: "", move: id.slice(1) } : ready(id) && { name: id }
  }

  /** What fits `mood`: one of her acts, else a move. */
  function moody(mood, move, lively) {
    const name = one(withMood(mood).filter((id) => id !== last)) || one(withMood(mood))
    if (!name) return { name: "", move }
    return ready(name) ? { name, move: lively } : null
  }

  const reactions = {
    glad: () => moody("glad", "bob", "bob"),
    nod: () => ({ name: "", move: "nod" }),
    hello: () => moody("glad", "perk", "perk"),
  }

  /** What to begin at `now`, null for nothing. */
  function pick(now) {
    if (situation === "busy") {
      if (now >= strong && has("busy")) return { name: "busy" }
      if (loops.work || loops.busy) return has("work") ? { name: "work" } : null
      return { name: "", move: "busy" }
    }
    if (answer && now > answer.until) answer = null
    if (answer && ["idle", "fail"].includes(situation)) {
      if (now < answer.from) return null
      return answer.kind
        ? reactions[answer.kind]()
        : has(answer.name)
          ? { name: answer.name }
          : null
    }
    if (sleeps()) return has("sleep") ? { name: "sleep" } : null
    if (situation === "idle" && held && !drawn(held))
      return has(held) ? { name: held, holds: true } : null
    if (now < rest) return null
    if (situation === "wait")
      return loops.wait ? (has("wait") ? { name: "wait" } : null) : { name: "", move: "call" }
    if (situation === "fail") return moody("sorry", "slump")
    if (held) return has(held) ? { name: held } : null
    return ofItsOwn() || null
  }

  function begin(what, now) {
    const { name, move = "" } = what
    const steps = stepsOf(what, now)
    working = name === "work" && !answer
    playing = {
      name,
      move,
      steps,
      lasts: timesOf(steps),
      from: now,
      speed: name === "sleep" && drawn(name) ? SLEEP_SPEED : 1,
      during: situation,
      answers: !!answer,
    }
    answer = null
    last = name || `~${move}`
    if (name === "busy")
      strong = now + (loops.work ? between(STRONG_AGAIN) : playing.lasts + between(STRONG_ALONE))
  }

  function ended(now) {
    const { during, answers } = playing
    if (["idle", "fail"].includes(during) || answers) rest = now + between(IDLE_REST)
    if (during === "wait") rest = now + CALL_AGAIN * 2 ** calls++
    playing = null
  }

  return {
    /** Answer a greeting with a loop or an act, another one than the last; one that works, waits or moves does not. */
    greet(now) {
      const wakes = sleeps()
      if (["", "busy", "wait"].includes(situation) || (playing && !wakes && !held)) return
      const all = [
        ...greets.filter((name) => loops[name]),
        ...withMood("glad"),
        ...withMood("idle"),
      ]
      const others = all.filter((name) => name !== last)
      const name = one(others.length ? others : all)
      const from = now + (wakes ? WAKES : 0)
      if (name) answer = { name, from, until: from + GREETING }
      else answer = { kind: "nod", from, until: from + GREETING }
      if (held) playing = null
    },

    /** The user is back after a while. */
    welcome(now) {
      if (["", "busy", "wait"].includes(situation)) return
      const from = now + (sleeps() ? WAKES : 0)
      answer = { kind: "hello", from, until: from + EVENT }
      playing = null
    },

    /** What it shows by its own will while nothing happens, "" for nothing. */
    hold(name) {
      const now = loops[name] ? name : ""
      if (now === held) return
      held = now
      if (playing?.during === "idle") playing = null
      if (held) rest = 0
    },

    /** What happens to the creature from `now` on, a word of `situationOf`; `done`: whether work that ends now is finished. */
    want(next, now, { done: finished = true } = {}) {
      const stops = situation === "busy" && !["busy", "wait"].includes(next)
      quiet = stops ? quiet || now : 0
      if (stops && now - quiet < PAUSE) return
      if (next === situation) return
      situation = next
      if (["busy", "wait"].includes(next)) answer = null
      if (next === "busy") began ||= now
      if (stops && next === "idle" && finished)
        answer = { kind: now - began >= LONG_WORK ? "glad" : "nod", from: now, until: now + EVENT }
      if (!["busy", "wait"].includes(next)) began = 0
      strong = calls = 0
      rest = next === "idle" ? now + between(IDLE_REST) : 0
      if (playing && !(next === "busy" && ["busy", "work"].includes(playing.name))) {
        const left = playing.lasts - (now - playing.from) * playing.speed
        if (left > SOON || next === "wait") playing = null
        working = false
      }
    },

    /** What is shown at `now`: the frame of a loop, or the still picture (`action` is "") in a pose; null for nothing but that. */
    at(now) {
      if (playing) {
        const through = (now - playing.from) * playing.speed
        if (through < playing.lasts) {
          const { name, move, steps } = playing
          let at = 0
          for (let sum = steps[0].ms; sum <= through; sum += steps[++at].ms);
          return { action: name, move, frame: steps[at].frame, pose: steps[at].pose }
        }
        // After a hidden time the clock has run on; what was missed is not made up for.
        ended(now)
      }
      const what = pick(now)
      if (!what) done()
      refused = !!what && !may(what.name || what.move, !!answer)
      if (!what || refused) {
        working = false
        // One without a place still shows what it holds or that it sleeps.
        const name = what && (what.holds || sleeps()) ? what.name : ""
        return resting(now, name)
      }
      begin(what, now)
      const [{ frame, pose }] = playing.steps
      return { action: playing.name, move: playing.move, frame, pose }
    },

    /** When `at` may give something else after `now`, as long as nobody greets or wants anything. */
    next(now) {
      let pause = quiet && now < quiet + PAUSE ? quiet + PAUSE : Infinity
      if (playing) {
        const through = (now - playing.from) * playing.speed
        let sum = 0
        for (const { ms } of playing.steps) if (sum <= through) sum += ms
        return Math.min(pause, playing.from + sum / playing.speed)
      }
      if (breath) pause = Math.min(pause, now + breathGoesOn(now + early))
      if (refused) return Math.min(pause, (Math.floor(now / TURN) + 1) * TURN)
      const from = answer && ["idle", "fail"].includes(situation) ? answer.from : rest
      return Math.min(pause, from > now ? from : now + LATER)
    },
  }
}
