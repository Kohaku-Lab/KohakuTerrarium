/** The switch for tools of packages, asked for what is started and where. */

import { ref, watch } from "vue"

import { placesAPI } from "@/state/places/placesApi"

/**
 * `names` are the tools of the config at `config()` that say nothing of where they
 * work, asked once a place is chosen (`place()`); `allowed` lets them run on the
 * computer the creature lives on (`node()`).
 */
export function usePackageTools({ config, place, node }) {
  const names = ref([])
  const allowed = ref(false)
  let asked = 0

  watch(
    () => (place() ? [config().trim(), node()] : ["", ""]),
    async ([path, on], [before] = []) => {
      if (path === before) return
      const mine = ++asked
      names.value = []
      allowed.value = false
      if (!path) return
      try {
        const { tools } = await placesAPI.packageTools(path, on)
        if (mine === asked) names.value = tools
      } catch {
        /* the start itself says what is wrong with the config */
      }
    },
    { immediate: true },
  )

  return { names, allowed }
}
