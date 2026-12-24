/** The conversations on screen, which tell a screen reader themselves what happens in them. */

const here = new Map()
const keyOf = (scope, tab) => `${scope}\0${tab}`

/** Count the conversation in; returns the function that takes it out again. */
export function heardHere(scope, tab) {
  const key = keyOf(scope, tab)
  here.set(key, (here.get(key) || 0) + 1)
  return () => {
    const left = here.get(key) - 1
    if (left > 0) here.set(key, left)
    else here.delete(key)
  }
}

export const isHeard = (scope, tab) => here.has(keyOf(scope, tab))
