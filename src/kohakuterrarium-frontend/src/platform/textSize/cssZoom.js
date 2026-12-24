/** How many px on the screen one px of `el` is: positions of the screen divided by it are its own. */
export const cssZoom = (el) => el?.currentCSSZoom || 1
