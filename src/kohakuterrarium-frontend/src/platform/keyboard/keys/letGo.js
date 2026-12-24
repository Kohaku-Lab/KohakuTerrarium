/**
 * The way out of what takes every key for itself, such as a screen or a terminal: Ctrl and
 * Alt pressed together and let go with no other key. By themselves they mean nothing there.
 */

const PAIR = new Set(["Control", "Alt"])

/** Call `leave` when that is done with the focus inside `el`. Returns the function that ends it. */
export function letGoOf(el, leave) {
  let armed = false
  const down = ({ key, ctrlKey, altKey }) => (armed = PAIR.has(key) && ctrlKey && altKey)
  const up = ({ key }) => {
    if (!armed || !PAIR.has(key)) return
    armed = false
    leave()
  }
  const off = () => (armed = false)
  const listeners = { keydown: down, keyup: up, pointerdown: off, focusout: off }
  for (const [type, run] of Object.entries(listeners)) el.addEventListener(type, run, true)
  return () => {
    for (const [type, run] of Object.entries(listeners)) el.removeEventListener(type, run, true)
  }
}
