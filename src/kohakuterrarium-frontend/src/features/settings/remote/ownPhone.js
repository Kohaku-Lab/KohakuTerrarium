import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"
import { useAuthStore } from "@/platform/hosts/auth"

/** Whether whoever is here has an account that lets only its own phone in, not every device. */
export function bringsOwnPhone() {
  const auth = useAuthStore()
  return auth.multiUserEnabled && !!auth.currentUser && !useRemoteAccessStore().self.can_manage
}
