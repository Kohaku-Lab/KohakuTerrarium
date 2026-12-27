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

/** Have every part of `detail` that is on the screen read on; false when one could not be read. */
export async function readOn(detail) {
  // A reader that fails before it waits counts as well.
  const reads = [...(readers.get(detail) || [])].map(async (read) => read())
  return (await Promise.allSettled(reads)).every((one) => one.status === "fulfilled")
}
