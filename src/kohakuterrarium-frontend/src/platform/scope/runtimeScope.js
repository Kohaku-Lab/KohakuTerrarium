import { effectScope } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { lastAccountOf } from "@/platform/hosts/lastAccount"
import { lastingWatch } from "@/platform/reactivity/lastingWatch"

const SAME_ORIGIN_SCOPE = "_same_origin"

/** The server and the account the page works with; until the server has said who that is, the last one. */
export function getRuntimeScope() {
  const hosts = useHostsStore()
  const user = hosts.activeUser
  const auth = useAuthStore()
  const sameOriginUser = hosts.activeHostId ? null : auth.sameOriginUser
  const userScope =
    user?.id ||
    user?.username ||
    hosts.activeUserToken ||
    sameOriginUser?.id ||
    sameOriginUser?.username ||
    (!hosts.activeHostId && !auth.ready && lastAccountOf(null)) ||
    "__anonymous__"
  return `${hosts.activeHostId || SAME_ORIGIN_SCOPE}:${userScope}`
}

/** Call back when the host or login changes, until the returned function is called, whoever started it. */
export function watchRuntimeScope(callback, options) {
  const scope = effectScope(true)
  scope.run(() => lastingWatch(getRuntimeScope, () => callback(), options))
  return () => scope.stop()
}
