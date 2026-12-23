/** Which shell a screen gets by itself, as a rule for the page and as media queries for `index.html`. */

const DESKTOP_MIN = 768

/** Whether it is the touch shell: for a finger whatever the width, for a mouse in a narrow window. */
export const isTouchScreen = ({ coarse, width }) => coarse || width < DESKTOP_MIN

export const TOUCH_MEDIA = `(pointer: coarse), (max-width: ${DESKTOP_MIN - 0.02}px)`
export const DESKTOP_MEDIA = `(min-width: ${DESKTOP_MIN}px) and (not (pointer: coarse))`
