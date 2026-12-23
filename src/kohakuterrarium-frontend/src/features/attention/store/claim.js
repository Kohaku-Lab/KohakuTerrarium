/** Which window of this browser notifies of a thing: the first that asks. */

const KEPT = 50

function kept(store) {
  try {
    const keys = JSON.parse(localStorage.getItem(store))
    return Array.isArray(keys) ? keys : []
  } catch {
    return []
  }
}

/** Whether no other window has shown `key` of `store`; from now on this one has. */
export function claim(store, key) {
  const keys = kept(store)
  if (keys.includes(key)) return false
  localStorage.setItem(store, JSON.stringify([...keys, key].slice(-KEPT)))
  return true
}
