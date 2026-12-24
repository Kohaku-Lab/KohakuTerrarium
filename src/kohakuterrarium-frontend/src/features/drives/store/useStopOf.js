/** What the page of one drive shows of its stop. */

import { computed } from "vue"

/**
 * `stop` for `StoppedDrive`, null while the drive goes on or its proposed end has a place
 * of its own; `decides` when the user may answer it there. Both arguments are functions:
 * the record, and whether anything can be done on this page.
 */
export function useStopOf(record, open) {
  const stop = computed(() => {
    const { stopped, drive_id } = record() || {}
    return stopped && stopped.reason !== "proposed" ? { drive_id, ...stopped } : null
  })
  const may = computed(() => (record()?.allowed_actions || []).includes("transition"))
  return { stop, decides: computed(() => !!stop.value && open() && may.value) }
}
