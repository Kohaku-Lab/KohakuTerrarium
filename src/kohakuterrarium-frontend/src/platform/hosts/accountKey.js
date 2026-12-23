/** Storage keys of what is remembered per backend host and signed-in user. */

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"

export function accountKey(prefix) {
  const hosts = useHostsStore()
  const user = hosts.activeHostId ? hosts.activeUser : useAuthStore().sameOriginUser
  return `${prefix}.${hosts.activeHostId || "_same_origin"}.${user?.id ?? "_anonymous"}`
}
