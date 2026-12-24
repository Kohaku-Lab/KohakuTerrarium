/** Whether the user asked the system for less motion: what moves is then simply there. */

const asked = () => window.matchMedia?.("(prefers-reduced-motion: reduce)")

export const lessMotion = () => Boolean(asked()?.matches)

/** The `behavior` of a scroll that shows the way when motion is welcome. */
export const smoothScroll = () => (lessMotion() ? "auto" : "smooth")

/** The `duration` of a movement in ms, 0 without motion. */
export const moveFor = (ms) => (lessMotion() ? 0 : ms)
