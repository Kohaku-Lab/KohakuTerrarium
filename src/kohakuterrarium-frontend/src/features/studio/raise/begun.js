/** What to say to the keeper of a creature whose page is about to open. */

const begun = new Map()

export function leaveForKeeper(name, text) {
  begun.set(name, text)
}

/** What the page of `name` has to tell the keeper, once. */
export function takeForKeeper(name) {
  const text = begun.get(name) || ""
  begun.delete(name)
  return text
}
