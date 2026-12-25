/** What stands over the creatures of a session until the user acts. */

import { computed, ref } from "vue"

import { readLocalJsonPref, writeLocalJsonPref } from "@/platform/prefs/uiPrefs"

const KEY = "kt.leftOut.folded"
// Sessions whose folded list is remembered, the latest ones.
const SESSIONS = 100

/**
 * `guards` holds the plugins that fail to check calls, each with its creature; `parts` what was
 * left out of the session, each `{kind, name, runs}` once. `fold()` hides the list or shows it.
 */
export function useStanding(instance) {
  const foldedIds = ref(readLocalJsonPref(KEY, null) || [])

  const all = computed(() =>
    (instance.value?.creatures || []).flatMap((creature) =>
      (creature.standing || []).map((one) => ({
        ...one,
        name: creature.name,
        creatureId: creature.creature_id,
      })),
    ),
  )
  const guards = computed(() => all.value.filter(({ kind }) => kind === "guard"))
  const parts = computed(() => {
    const found = new Map()
    for (const { kind, parts: left } of all.value) {
      if (kind !== "left_out") continue
      for (const part of left) found.set(JSON.stringify([part.kind, part.name, part.runs]), part)
    }
    return [...found.values()]
  })
  const folded = computed(() => foldedIds.value.includes(instance.value?.id))

  function fold() {
    const { id } = instance.value
    const others = foldedIds.value.filter((one) => one !== id)
    foldedIds.value = folded.value ? others : [...others.slice(1 - SESSIONS), id]
    writeLocalJsonPref(KEY, foldedIds.value)
  }

  return { guards, parts, folded, fold }
}
