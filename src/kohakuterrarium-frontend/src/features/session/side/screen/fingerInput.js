import { wheelNotches } from "@/features/session/side/screen/screenInput"

/** A finger that rests this long holds the mouse button. */
export const HOLD_MS = 450
/** CSS pixels a finger may slip and still tap. */
const SLIP = 10
/** The finger, or the left button, is down on the screen itself. */
const PRESSED = ["touch", "swipe", "drag"]

/**
 * One finger on the picture of a screen. On one that is used with a mouse a tap clicks, a drag
 * scrolls what lies under it, a drag after a rest drags with the left button, and a rest alone
 * clicks the right one. A screen that is itself `touched` gets the finger as it is. `send` gets the
 * steps, `at` turns an event into a point of the screen, and `share` is the size of the picture over
 * that of the screen. `up` tells whether a place was pressed, and not only passed over.
 */
export function fingerInput({ send, at, share, touched = () => false }) {
  let id = null
  let start = null
  let last = null
  let doing = ""
  let timer = 0
  let notches = null

  const press = (what, event, button) => send({ do: what, ...at(event), button })
  const moved = (event) => Math.hypot(event.clientX - start.clientX, event.clientY - start.clientY)

  function down(event) {
    if (id !== null) return
    id = event.pointerId
    start = last = { clientX: event.clientX, clientY: event.clientY }
    if (touched()) {
      doing = "touch"
      return press("down", start, "left")
    }
    doing = "tap"
    timer = setTimeout(() => (doing = "rest"), HOLD_MS)
  }

  function move(event) {
    if (event.pointerId !== id) return
    if (doing === "touch" && moved(event) > SLIP) doing = "swipe"
    if (doing === "tap" && moved(event) > SLIP) {
      clearTimeout(timer)
      doing = "scroll"
      notches = wheelNotches()
    } else if (doing === "rest" && moved(event) > SLIP) {
      doing = "drag"
      press("down", start, "left")
    }
    if (PRESSED.includes(doing)) send({ do: "move", ...at(event) })
    if (doing !== "scroll") return
    const by = (axis) => (last[axis] - event[axis]) / share()
    const turned = notches.add({ deltaX: by("clientX"), deltaY: by("clientY"), deltaMode: 0 })
    last = { clientX: event.clientX, clientY: event.clientY }
    if (turned) send({ do: "scroll", ...at(start), ...turned })
  }

  function up(event) {
    if (event.pointerId !== id) return false
    if (PRESSED.includes(doing)) press("up", event, "left")
    else if (event.type !== "pointercancel" && doing !== "scroll") {
      const button = doing === "rest" ? "right" : "left"
      press("down", start, button)
      press("up", start, button)
    }
    stop()
    return doing !== "scroll" && doing !== "swipe"
  }

  function stop() {
    clearTimeout(timer)
    id = null
  }

  return { down, move, up, stop }
}
