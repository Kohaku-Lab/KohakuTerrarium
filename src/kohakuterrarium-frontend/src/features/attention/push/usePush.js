/**
 * What notifications of a closed KT need of an open page. Nothing of it is loaded before
 * they are switched on in this browser, or the server asks where the user is.
 */

import { watch } from "vue"

import { keptPush } from "@/features/attention/push/kept"
import { useAuthStore } from "@/platform/hosts/auth"
import { getRuntimeScope } from "@/platform/scope/runtimeScope"
import { tellHere } from "@/platform/ws/serverChanges/feed"

export function usePush() {
  const auth = useAuthStore()
  tellHere(async () => (await import("@/features/attention/push/here")).whereIsUser())
  watch(
    () => auth.ready && getRuntimeScope(),
    async (ready) => {
      if (ready && keptPush()) (await import("@/features/attention/push/renew")).keepRenewed()
    },
    { immediate: true },
  )
}
