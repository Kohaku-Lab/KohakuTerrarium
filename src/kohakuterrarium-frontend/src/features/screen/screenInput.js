/** The user's mouse and keyboard on the picture of a creature's screen, as steps for its server. Pure functions. */

const BUTTONS = ["left", "middle", "right"]
const MODIFIERS = new Set(["Control", "Shift", "Alt", "AltGraph", "Meta", "CapsLock", "NumLock"])
/** Keys that say nothing by themselves: their text arrives as an input event. */
const LATER = new Set(["Process", "Unidentified", "Dead"])
/** What browsers call one notch of a wheel, in pixels and in lines. */
const NOTCH_PIXELS = 100
const NOTCH_LINES = 3

/** The point of the screen of `size` under `event`, for a picture drawn in `rect`. */
export function pointAt(event, rect, [width, height]) {
  const along = (at, from, length, full) => {
    const value = Math.round(((at - from) / (length || 1)) * full)
    return Math.max(0, Math.min(full - 1, value))
  }
  return {
    x: along(event.clientX, rect.left, rect.width, width),
    y: along(event.clientY, rect.top, rect.height, height),
  }
}

export const buttonOf = (event) => BUTTONS[event.button] || "left"

/** The step a key press stands for, or null when it is none or comes as text. */
export function keyStep(event, { mac = false } = {}) {
  const { key } = event
  if (event.isComposing || !key || MODIFIERS.has(key) || LATER.has(key)) return null
  const typed = [...key].length === 1
  const altGr = event.getModifierState?.("AltGraph")
  // On a Mac, Option types characters and Command does what Ctrl does elsewhere.
  const ctrl = event.ctrlKey || (mac && event.metaKey)
  const alt = event.altKey && !(mac && typed)
  const cmd = event.metaKey && !mac
  if (typed && (altGr || !(ctrl || alt || cmd))) return { do: "type", text: key }
  const names = [ctrl && "ctrl", alt && "alt", event.shiftKey && "shift", cmd && "super"]
  const name = key === " " ? "space" : key.toLowerCase()
  return { do: "key", keys: [...names.filter(Boolean), name].join("+") }
}

/** Whether a key press pastes; the browser then hands over the text itself. */
export const isPaste = (event) =>
  event.key?.toLowerCase() === "v" && !event.altKey && Boolean(event.ctrlKey || event.metaKey)

/** Adds up wheel movements; `add` returns the whole notches they make, as `{dx, dy}`, or null. */
export function wheelNotches() {
  const rest = { x: 0, y: 0 }
  const whole = (axis, delta, mode) => {
    const notch = mode === 1 ? NOTCH_LINES : mode === 2 ? 1 : NOTCH_PIXELS
    rest[axis] += delta / notch
    const count = Math.trunc(rest[axis])
    rest[axis] -= count
    return count
  }
  return {
    add(event) {
      const dx = whole("x", event.deltaX, event.deltaMode)
      const dy = whole("y", event.deltaY, event.deltaMode)
      return dx || dy ? { dx, dy } : null
    },
  }
}
