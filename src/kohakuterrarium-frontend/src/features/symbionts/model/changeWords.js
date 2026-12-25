/** What a manager changed in a session with `kt_change`, in the words of the page. */

const GATE = "permgate"

function timesKey(entry) {
  if (entry.remove) return "times.gone"
  if (!entry.daily_at || entry.days) return "times"
  return "times.daily"
}

/** The end of the key `symbionts.change.*` for `entry`; empty when it lacks what they tell. */
function keyOf(entry) {
  switch (entry.do) {
    case "interrupt":
    case "remove_creature":
      return entry.creature ? entry.do : ""
    case "stop":
    case "end":
      return entry.do
    case "hide":
      return entry.on === false ? "hide.not" : "hide"
    case "move":
      return entry.name ? "move" : "move.here"
    case "times":
      return timesKey(entry)
    case "rename":
    case "add_creature":
      return entry.name ? entry.do : ""
    case "model":
      return entry.now ? (entry.was ? "model" : "model.new") : ""
    case "switch":
      if (entry.name === GATE) return entry.on ? "asks" : "asks.not"
      return entry.on ? "on" : "off"
    case "channel":
    case "wire":
      return entry.name ? entry.do + (entry.remove ? ".gone" : "") : ""
    default:
      return ""
  }
}

/** The key of the words for `entry`, which take its own values and `who`; "" without any. */
export const changeKey = (entry) => {
  const key = keyOf(entry)
  return key && `change.${key}`
}
