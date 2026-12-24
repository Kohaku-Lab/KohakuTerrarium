import { wheelNotches } from "@/features/session/side/screen/screenInput"

/** A finger that rests this long holds the mouse button. */
export const HOLD_MS = 450
/** CSS pixels a finger may slip and still tap. */
const SLIP = 10

/**
 * One finger on the picture of a screen that is used with a mouse. A tap clicks, a drag scrolls
 * what lies under it, a drag after a rest drags with the left button, and a rest alone clicks the
 * right one. `send` gets the steps, `at` turns an event into a point of the screen, and `share` is
 * the size of the picture over that of the screen. `up` tells whether something was pressed.
 */
export function fingerInput({ send, at, share }) {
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
    doing = "tap"
    timer = setTimeout(() => (doing = "rest"), HOLD_MS)
  }

  function move(event) {
    if (event.pointerId !== id) return
    if (doing === "tap" && moved(event) > SLIP) {
      clearTimeout(timer)
      doing = "scroll"
      notches = wheelNotches()
    } else if (doing === "rest" && moved(event) > SLIP) {
      doing = "drag"
      press("down", start, "left")
    }
    if (doing === "drag") send({ do: "move", ...at(event) })
    if (doing !== "scroll") return
    const by = (axis) => (last[axis] - event[axis]) / share()
    const turned = notches.add({ deltaX: by("clientX"), deltaY: by("clientY"), deltaMode: 0 })
    last = { clientX: event.clientX, clientY: event.clientY }
    if (turned) send({ do: "scroll", ...at(start), ...turned })
  }

  function up(event) {
    if (event.pointerId !== id) return false
    if (doing === "drag") press("up", event, "left")
    else if (event.type !== "pointercancel" && doing !== "scroll") {
      const button = doing === "rest" ? "right" : "left"
      press("down", start, button)
      press("up", start, button)
    }
    stop()
    return doing !== "scroll"
  }

  function stop() {
    clearTimeout(timer)
    id = null
  }

  return { down, move, up, stop }
}
