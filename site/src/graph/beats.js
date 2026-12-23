/** Times a story by what a newcomer has to read and see: one thing happens, then there is a rest. All times are seconds. */

/** How long one message travels along one edge, how long a creature or an edge takes to appear, and how long one look takes. */
export const HOP = 1.7
export const GROW = 1.3
export const LOOK = 2

/** The time it takes to read a text: five Chinese characters or three other words a second. */
export function reading(text) {
  const signs = text.match(/[\u3400-\u9fff]/g)?.length ?? 0
  const words = text.replace(/[\u3400-\u9fff]/g, ' ').match(/[\p{L}\p{N}][\p{L}\p{N}’'./_-]*/gu)?.length ?? 0
  return signs / 5 + words / 3
}

/** A creature says something; it stays until it can be read. */
export const says = (id, text, who) => [(w) => w.say(id, text, who), reading(text) + LOOK, (w) => w.hush()]

/** Something changes, and stays alone for `seconds`. */
export const change = (act, seconds = GROW + LOOK * 0.7) => [act, seconds]

/** A message into a channel and out of it, or along a wire. */
export const sends = (from, channel) => change((w) => w.send(from, channel), HOP * 2 + 0.5)
export const wires = (from, to) => change((w) => w.wire(from, to), HOP + 0.5)

/** Puts the beats of one scene in a row: `{ name, length, steps }`, where a step is `[time, action]`. */
export function scene(name, beats, more = {}) {
  const steps = []
  let time = 0
  for (const [act, seconds, after] of beats) {
    steps.push([time, act])
    time += seconds
    if (after) steps.push([time - 0.01, after])
  }
  return { name, ...more, length: time, steps }
}

/** A beat that begins with one more thing, such as the state of who speaks. */
export const along = (first, [act, ...rest]) => [(w) => { first(w); act(w) }, ...rest]
