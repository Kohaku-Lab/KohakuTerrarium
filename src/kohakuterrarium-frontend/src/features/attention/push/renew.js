/** Keeps the server's record of this browser up to date, where notifications are on. */

import { effectScope, watch } from "vue"

import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { renewPush } from "@/features/attention/push/push"
import { useLocaleStore } from "@/platform/i18n/locale"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { sayHere } from "@/platform/ws/serverChanges/feed"

let started = false

/** Renew it now, and again for another login, language or choice of notifications. */
export function keepRenewed() {
  if (started) return
  started = true
  const { state } = useAttentionPrefs()
  const locale = useLocaleStore()
  effectScope(true).run(() =>
    watch(
      () => [getRuntimeScope(), state.notifyWaiting, state.notificationPreview, locale.locale],
      async () => {
        try {
          await renewPush()
        } catch (error) {
          // The next start of the page tries again.
          console.warn("Notifications for a closed page were not renewed:", error)
        }
      },
      { immediate: true },
    ),
  )
  sayHere()
}
