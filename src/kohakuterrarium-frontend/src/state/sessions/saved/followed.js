/** Who shows something of a running session, and reads it on while the session goes on. */

import { onActivated, onDeactivated, onMounted, onUnmounted } from "vue"

// The store of a session → what reads on the parts that are on the screen.
const readers = new WeakMap()

/**
 * Have `read()` called whenever there is news of the session of `detail`, for as long as the
 * calling component is on the screen. It adds what is new and leaves the rest as it stands.
 */
export function useFollowed(detail, read) {
  const begin = () => readers.set(detail, (readers.get(detail) || new Set()).add(read))
  const end = () => readers.get(detail)?.delete(read)
  onMounted(begin)
  onActivated(begin)
  onDeactivated(end)
  onUnmounted(end)
}

/** Have every part of `detail` that is on the screen read on; one that fails is read the next time. */
export function readOn(detail) {
  return Promise.allSettled([...(readers.get(detail) || [])].map((read) => read()))
}
