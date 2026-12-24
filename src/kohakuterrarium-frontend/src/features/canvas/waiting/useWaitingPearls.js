/** Saves what the user wrote in pearls while their machine was away, whichever session is open. */

import { computed, onBeforeUnmount, watch } from "vue"

import { textsChanged, waitingTexts } from "@/features/canvas/waiting/waitingTexts"
import { useClusterStore } from "@/features/cluster/store/cluster"
import { useInstancesStore } from "@/features/shell/store/instances"
import { loadPart } from "@/platform/pageVersion/lazyView"
import { createVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const LOOK_MS = 15000

/** Look for the sessions of all waiting texts, now and whenever one may have come back. */
export function useWaitingPearls() {
  const instances = useInstancesStore()
  const cluster = useClusterStore()
  const waiting = computed(() => (textsChanged.value, waitingTexts()))
  const some = computed(() => Object.keys(waiting.value).length > 0)
  const running = computed(() =>
    instances.list
      .flatMap((one) => [one.id, ...(one.creatures || []).map((c) => `${c.name} ${c.status}`)])
      .join("|"),
  )
  let busy = null
  let again = false

  async function look() {
    if (busy) return void (again = true)
    again = false
    busy = loadPart(() => import("@/features/canvas/waiting/deliver"))
      .then(({ deliverTexts }) => deliverTexts(waitingTexts()))
      .catch((error) => console.error("Waiting texts were not saved:", error))
    await busy
    busy = null
    if (again && some.value) void look()
  }

  const interval = createVisibilityInterval(look, LOOK_MS)
  watch(
    some,
    (now) => {
      if (!now) return interval.stop()
      interval.start()
      void look()
    },
    { immediate: true },
  )
  watch([running, () => cluster.awayKey], () => some.value && void look())

  const changedElsewhere = () => (textsChanged.value += 1)
  window.addEventListener("storage", changedElsewhere)
  onBeforeUnmount(() => {
    interval.stop()
    window.removeEventListener("storage", changedElsewhere)
  })
}
