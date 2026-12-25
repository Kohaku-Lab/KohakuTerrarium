/** The first list of the page has the line to itself: what is drawn beside it later waits until it is here. */

// A list that takes longer than this, or a page with a login before it, holds nothing up.
const PATIENCE_MS = 4000

let arrived = null
let list = Promise.resolve()

/** From here on the first list is on its way. */
export function awaitFirstList() {
  list = new Promise((resolve) => {
    arrived = resolve
    setTimeout(resolve, PATIENCE_MS)
  })
}

export const firstListArrived = () => arrived?.()

/** Settles once the first list is here, at once on a page that waits for none. */
export const afterFirstList = () => list
