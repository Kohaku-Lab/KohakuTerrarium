import { watch } from "vue"

import { useAccessStore } from "@/stores/access"
import { useAuthStore } from "@/stores/auth"
import { useHostsStore } from "@/stores/hosts"

/** Keeps the access store at the account that is signed in on the active host. */
export function useAccess() {
  const access = useAccessStore()
  const auth = useAuthStore()
  const hosts = useHostsStore()
  watch(
    () => [
      hosts.activeHostId,
      hosts.activeHost?.adminToken,
      auth.multiUserEnabled,
      auth.currentUser?.id,
      auth.currentUser?.role,
    ],
    () => void access.load(),
    { immediate: true },
  )
}
