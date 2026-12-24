/** A step of a creature on its screen, in the words of the language. */

/** Kinds that are named as another one; `check` ticks a box only in a browser. */
const SAME = { press: "key", hover: "move", picture: "look", down: "click", hold: "key" }
const nameOf = (kind, place) =>
  kind === "check" ? (place === "browser" ? "tick" : "look") : SAME[kind] || kind

/** `step` as the server tells it; empty for a kind this page does not know. */
export function stepText(step, place, t) {
  if (!step || step.kind === "up") return ""
  const key = `side.screen.step.${nameOf(step.kind, place)}`
  if (step.target) {
    const text = t(`${key}.it`, { it: step.target })
    if (text !== `${key}.it`) return text
  }
  const text = t(key)
  return text === key ? "" : text
}
