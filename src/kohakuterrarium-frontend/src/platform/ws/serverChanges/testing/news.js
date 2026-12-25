/** stands for `../feed.js` in a test, which says itself what changed on the server. */

const watchers = new Map()

export function watchKind(kind, watcher) {
  const one = { watcher }
  if (!watchers.has(kind)) watchers.set(kind, new Set())
  watchers.get(kind).add(one)
  return () => watchers.get(kind).delete(one)
}

/** Another window, or a creature, changed something of `kind`. */
export function tellChanged(kind) {
  for (const { watcher } of [...(watchers.get(kind) || [])]) watcher.changed()
}
