/**
 * When a figure plays which loop. A run begins with the strong loop, goes on
 * with the quiet one and shows the strong one now and then. In the quiet one the
 * hands go on and rest, and the little event of the loop happens only sometimes.
 * An idle creature stands still for long and moves once; one that waits calls at
 * once and each time later; one that sleeps goes on slowly. An idle one that is
 * greeted moves soon. A loop of one picture does not move and needs no place.
 *
 * `at(now)` gives `{action, frame}`, or null for the still picture; `next(now)` when that may change.
 */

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
// One that wakes up stands still for a moment first.
const WAKES = 600
// A greeting that could not be answered by then is let go.
const GREETING = 4 * SECOND
// A loop that ends sooner than this is shown to its end before another begins.
const SOON = SECOND
// A run that goes on again this soon has not ended.
const PAUSE = 400
// Those without a place ask again together, each time this long has passed.
const TURN = SECOND
// How soon one asks again whose picture is not here.
const LATER = 30 * SECOND

/**
 * `loops` by name as `{ms: [...]}`, with `again: [last, first]` when after the frame `last`
 * the hands may go on with `first`; `ready(name)` says whether its picture is
 * here; `may(name, greeted)` asks for a place among those that move at once and
 * `done()` gives it back; `greets` are the loops that answer a greeting.
 */
export function createTempo(
  loops,
  {
    random = Math.random,
    ready = () => true,
    may = () => true,
    done = () => {},
    greets = ["idle", "work", "busy"],
  } = {},
) {
  const between = ([from, to]) => from + random() * (to - from)
  const length = (steps) => steps.reduce((sum, [, ms]) => sum + ms, 0)
  let situation = ""
  let playing = null
  let rest = 0
  let strong = 0
  let calls = 0
  let quiet = 0
  // The answer to a greeting, as `{name, from}`.
  let answer = null
  let last = ""
  let refused = false
  let event = 0
  // Whether her hands stand at the frame from where they may go on.
  let working = false
  let rested = false

  /** The frames of the loop `name` from now on, as `[frame, ms]`. */
  function stepsOf(name, now) {
    const { ms, again } = loops[name]
    const part = (from, to) => ms.slice(from, to).map((lasting, at) => [from + at, lasting])
    if (name !== "work" || !again || answer) return part(0, ms.length)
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
    if (rested) return [[end, between(HANDS_REST)]]
    return first > end ? [...part(first, ms.length), ...back()] : part(first, end + 1)
  }

  /** The loop to begin at `now`, "" for none. */
  function pick(now) {
    const has = (name) => !!loops[name] && ready(name)
    if (situation === "busy") {
      if (now >= strong && has("busy")) return "busy"
      return has("work") ? "work" : ""
    }
    if (answer && now > answer.from + GREETING) answer = null
    if (situation === "idle" && answer)
      return now >= answer.from && has(answer.name) ? answer.name : ""
    return now >= rest && has(situation) ? situation : ""
  }

  function begin(name, now) {
    const steps = stepsOf(name, now)
    working = name === "work" && !answer
    playing = {
      name,
      steps,
      lasts: length(steps),
      from: now,
      speed: name === "sleep" ? SLEEP_SPEED : 1,
      greets: !!answer,
    }
    answer = null
    last = name
    if (name === "busy")
      strong = now + (loops.work ? between(STRONG_AGAIN) : playing.lasts + between(STRONG_ALONE))
  }

  function ended(now) {
    if (playing.name === "idle" || playing.greets) rest = now + between(IDLE_REST)
    if (playing.name === "wait") rest = now + CALL_AGAIN * 2 ** calls++
    playing = null
  }

  const fits = () =>
    situation === "busy" ? ["busy", "work"].includes(playing.name) : playing.name === situation

  return {
    /** Answer a greeting with a loop, another one than the last; one that works, waits or moves does not. */
    greet(now) {
      const sleeps = situation === "sleep"
      if (!(sleeps || situation === "idle") || (playing && !sleeps)) return
      const all = greets.filter((name) => loops[name])
      const others = all.filter((name) => name !== last)
      const from = others.length ? others : all
      const name = from[Math.floor(random() * from.length)]
      answer = name ? { name, from: now + (sleeps ? WAKES : 0) } : null
    },

    /** What happens to the creature from `now` on, a word of `situationOf`. */
    want(next, now) {
      const stops = situation === "busy" && !["busy", "wait"].includes(next)
      quiet = stops ? quiet || now : 0
      if (stops && now - quiet < PAUSE) return
      if (next === situation) return
      situation = next
      if (["busy", "wait"].includes(next)) answer = null
      strong = calls = 0
      rest = next === "idle" ? now + between(IDLE_REST) : 0
      if (playing && !fits()) {
        const left = playing.lasts - (now - playing.from) * playing.speed
        if (left > SOON || next === "wait") playing = null
        working = false
      }
    },

    at(now) {
      if (playing) {
        const through = (now - playing.from) * playing.speed
        if (through < playing.lasts) {
          const { name, steps } = playing
          let at = 0
          for (let sum = steps[0][1]; sum <= through; sum += steps[++at][1]);
          return { action: name, frame: steps[at][0] }
        }
        // After a hidden time the clock has run on; what was missed is not made up for.
        ended(now)
      }
      const name = pick(now)
      const moves = !!name && loops[name].ms.length > 1
      if (!moves) done()
      refused = moves && !may(name, !!answer)
      if (!name || refused) {
        working = false
        return null
      }
      begin(name, now)
      return { action: name, frame: playing.steps[0][0] }
    },

    /** When `at` may give something else after `now`, as long as nobody greets or wants anything. */
    next(now) {
      const pause = quiet && now < quiet + PAUSE ? quiet + PAUSE : Infinity
      if (playing) {
        const through = (now - playing.from) * playing.speed
        let sum = 0
        for (const [, lasting] of playing.steps) if (sum <= through) sum += lasting
        return Math.min(pause, playing.from + sum / playing.speed)
      }
      if (refused) return Math.min(pause, (Math.floor(now / TURN) + 1) * TURN)
      const from = situation === "idle" && answer ? answer.from : rest
      return Math.min(pause, from > now ? from : now + LATER)
    },
  }
}
