/**
 * The session's drives store, shared by the dock, the drives widget, the
 * drive detail and the Status table. Keyed by the shell's instance id
 * (fixed for the shell's life), so a graph merge — which changes
 * `ctx.sessionId` — keeps one store; the store (re)loads whenever the
 * session id changes. With `poll`, it reconciles when the owner is shown
 * and whenever the server reports a change while it stays shown; `kept` owners (inside KeepAlive)
 * pause when deactivated.
 */

import { onBeforeUnmount, onMounted, watch } from "vue"

import { useDrivesStore } from "@/features/drives/store/drives"
import { useWhileShown } from "@/platform/time/useWhileShown"
import { createChangePoller, driveKind } from "@/platform/ws/serverChanges/poller"

export const DRIVE_POLL_MS = 8000

export function useSessionDrives(ctx, { poll = false, kept = false } = {}) {
  const store = useDrivesStore(ctx.instanceId.value || undefined)
  const ensureLoaded = () => {
    const sid = ctx.sessionId.value
    if (sid && store.sessionId !== sid) return store.load(sid)
    return null
  }
  watch(() => ctx.sessionId.value, ensureLoaded, { immediate: true })

  if (poll) {
    const poller = createChangePoller(
      () => driveKind(store.sessionId),
      () => store.reconcile(),
      DRIVE_POLL_MS,
    )
    const start = () => {
      if (!ensureLoaded() && store.sessionId && !store.loading) store.reconcile()
      poller.start()
    }
    if (kept) {
      useWhileShown(start, () => poller.stop())
    } else {
      onMounted(start)
      onBeforeUnmount(() => poller.stop())
    }
  }
  return { store, ensureLoaded }
}
