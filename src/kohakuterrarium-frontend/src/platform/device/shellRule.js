/** Which shell a screen gets by itself, as a rule for the page and as media queries for `index.html`. */

const DESKTOP_MIN = 768
const PHONE_MAX = 600

/** Where a browser keeps the layout that was chosen for it, and the shell of each choice but `auto`. */
export const CHOSEN_LAYOUT = "kt.density.override"
export const SHELL_OF = {
  compact: "touch",
  tablet: "touch",
  desktop: "desk",
  regular: "desk",
  expansive: "desk",
}

/** Whether it is the touch shell: for a finger whatever the width, for a mouse in a narrow window. */
export const isTouchScreen = ({ coarse, width }) => coarse || width < DESKTOP_MIN

/** `desktop`, `tablet` or `phone`: what kind of screen this is, however it is turned. */
export function screenKind() {
  if (!globalThis.matchMedia?.("(pointer: coarse)")?.matches) return "desktop"
  return Math.min(screen.width, screen.height) < PHONE_MAX ? "phone" : "tablet"
}

export const TOUCH_MEDIA = `(pointer: coarse), (max-width: ${DESKTOP_MIN - 0.02}px)`
export const DESKTOP_MEDIA = `(min-width: ${DESKTOP_MIN}px) and (not (pointer: coarse))`
