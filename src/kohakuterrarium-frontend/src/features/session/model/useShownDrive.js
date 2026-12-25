/**
 * Keeps the drive that a view shows selected in the session's drives store, and its
 * progress, deliveries and history as the server has them.
 *
 * Most of that changes without a new revision of the drive, some of it only after the
 * drive has ended: the server takes back what it had not handed over yet.
 */

import { watch } from "vue"

import { useWhileShown } from "@/platform/time/useWhileShown"
import { createChangePoller, oneDriveKind } from "@/platform/ws/serverChanges/poller"

const DETAIL_BEAT_MS = 8000

export function useShownDrive({ store, ensureLoaded }, driveId) {
  const revision = () => store.records[driveId.value]?.revision
  const reload = () =>
    store.selectedId === driveId.value ? store.loadDetail(driveId.value) : undefined

  // A fresh load clears the selection, also one after a new start of KT.
  watch(
    [driveId, () => store.loaded && !store.selectedId],
    async ([id]) => {
      await ensureLoaded()
      if (id && store.loaded && store.selectedId !== id) store.select(id)
    },
    { immediate: true },
  )
  watch([driveId, revision], ([id, now], [idBefore, before]) => {
    if (id === idBefore && before !== undefined && now !== undefined) reload()
  })

  const beat = createChangePoller(
    () => oneDriveKind(store.sessionId, driveId.value),
    reload,
    DETAIL_BEAT_MS,
  )
  useWhileShown(beat.start, beat.stop)
}
