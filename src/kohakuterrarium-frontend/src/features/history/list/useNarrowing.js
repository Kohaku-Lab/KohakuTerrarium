import { computed, ref } from "vue"

import { monthsSince, rangeOf } from "@/features/history/list/narrow"
import { sessionAPI } from "@/platform/api/api"

/**
 * The month and the creature that a list of saved sessions is narrowed to ("" for all), and
 * what there is to choose from once `load()` has asked. `from` is an earlier choice.
 */
export function useNarrowing(from = null) {
  const month = ref(from?.month || "")
  const creature = ref(from?.creature || "")
  const known = ref({ oldest: "", creatures: [] })

  const months = computed(() => monthsSince(known.value.oldest))
  const creatures = computed(() => {
    const { creatures: all } = known.value
    const gone = creature.value && !all.some(({ name }) => name === creature.value)
    return gone ? [{ name: creature.value, count: 0 }, ...all] : all
  })
  const narrowed = computed(() => Boolean(month.value || creature.value))
  /** What the server is asked for. */
  const params = computed(() => ({
    ...(month.value ? rangeOf(month.value) : {}),
    ...(creature.value ? { creature: creature.value } : {}),
  }))

  async function load() {
    const data = await sessionAPI.choices().catch(() => null)
    if (data) known.value = { oldest: data.oldest || "", creatures: data.creatures || [] }
  }

  function clear() {
    month.value = ""
    creature.value = ""
  }

  return { month, creature, months, creatures, narrowed, params, load, clear }
}
