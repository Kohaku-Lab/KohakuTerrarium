/** The app of a phone and this page know of each other; once, for the page as a whole. */

import { onScopeDispose, watch } from "vue"

import { useAuthStore } from "@/platform/hosts/auth"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { hand } from "@/platform/device/phoneHands"
import { useHostsStore } from "@/platform/hosts/hosts"
import { followPeople } from "@/features/atHand/people"
import { followWanted } from "@/features/atHand/wanted"

export function useAtHand() {
  const auth = useAuthStore()
  let stops = []
  const stop = () => {
    for (const one of stops) one()
    stops = []
  }
  watch(
    // What came from outside waits for the login.
    () => auth.ready && !auth.gate && useHostsStore().isSameOrigin,
    (ready) => {
      stop()
      if (!ready) return
      hand("headers", { headers: hostHeaders() })
      stops = [followPeople(), followWanted()]
    },
    { immediate: true },
  )
  onScopeDispose(stop)
}
