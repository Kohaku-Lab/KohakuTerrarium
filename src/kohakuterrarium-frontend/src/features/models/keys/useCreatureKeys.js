import { computed, ref, watch } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { terrariumAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * The keys that the creature `name()` of the session `sid()` can use with its `model()`: `told`
 * is what the server says, null while there is nothing to choose.
 */
export function useCreatureKeys(sid, name, model) {
  const told = ref(null)
  const busy = ref(false)
  const error = ref("")
  const at = computed(() => (sid() && name() ? `${sid()}\n${name()}` : ""))

  async function perform(call) {
    const place = at.value
    if (!place) return
    const found = await call(...place.split("\n"))
    if (place === at.value) told.value = found.keys?.length > 1 ? found : null
  }

  const load = () => perform(terrariumAPI.getCreatureKeys).catch(() => {})

  /** Use the key `id` before the others, "" for the order of the settings. */
  async function choose(id) {
    if (busy.value) return
    busy.value = true
    error.value = ""
    try {
      await perform((session, creature) => terrariumAPI.chooseCreatureKey(session, creature, id))
    } catch (err) {
      error.value = apiErrorDetail(err)
    } finally {
      busy.value = false
    }
  }

  watch(
    [at, () => model()],
    ([place], [before] = []) => {
      if (place !== before) told.value = null
      error.value = ""
      load()
    },
    { immediate: true },
  )
  useServerChanged(["settings"], load)

  return { told, busy, error, load, choose }
}
