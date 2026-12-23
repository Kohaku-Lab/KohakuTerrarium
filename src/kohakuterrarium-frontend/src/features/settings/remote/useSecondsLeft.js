import { computed, onBeforeUnmount, ref, watch } from "vue"

import { useRemoteAccessStore } from "@/features/settings/remote/remoteAccess"

/**
 * Counts down the seconds the server gave with `of(status)`, and reads the
 * switch again when they are over. `null` while there is nothing to count.
 */
export function useSecondsLeft(of) {
  const remote = useRemoteAccessStore()
  const now = ref(Date.now())
  const left = computed(() => {
    const seconds = of(remote.status)
    if (seconds == null) return null
    return Math.max(0, Math.ceil(seconds - (now.value - remote.readAt) / 1000))
  })
  let timer = null
  watch(
    () => left.value === null,
    (nothing) => {
      clearInterval(timer)
      now.value = Date.now()
      timer = nothing ? null : setInterval(() => (now.value = Date.now()), 1000)
    },
    { immediate: true },
  )
  watch(left, (seconds) => {
    if (seconds === 0) remote.refresh()
  })
  onBeforeUnmount(() => clearInterval(timer))
  return left
}
