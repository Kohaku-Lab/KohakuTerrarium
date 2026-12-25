/** What the figure of a creature follows when the creature is a Gems. */

import { computed } from "vue"

import { useGemsStore } from "@/features/gems/store/gems"

/**
 * `holds`: the act it has chosen, "" for none; `sleep`: when it sleeps, as `useSleep` takes
 * it. `gem()` is its row, null for any other creature.
 */
export function figureOfGem(gem) {
  const holds = computed(() => gem()?.figure || "")
  const night = () => !!gem()?.quiet_hours
  return { holds, sleep: { night, naps: () => !holds.value } }
}

/** The row of the Gems that a creature is, null for any other. */
export function gemOfCreature(session, creature) {
  if (!session || !creature) return null
  const { gems } = useGemsStore()
  return gems.find((gem) => gem.session_id === session && gem.creature_id === creature) || null
}
