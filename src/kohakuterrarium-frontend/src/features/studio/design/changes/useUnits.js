/** What the last answer of the keeper changed in the creature that is open, and taking it back. */

import { computed, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { changedUnits, isPartId, takenBack } from "@/features/studio/design/changes/units"
import { raiseAPI } from "@/features/studio/store/api"
import { useStudioCreatureStore, withNamedEntries } from "@/features/studio/store/creature"

const copy = (value) => (value === undefined ? undefined : JSON.parse(JSON.stringify(value)))

/** What the last generation of the keeper has that the one before had not, null without one. */
async function lastOf(name) {
  const { generations } = await raiseAPI.generations(name)
  const last = generations.find((one) => one.by === "keeper")
  if (!last) return null
  const { before, now, files } = await raiseAPI.changes(name, last.id)
  return new Set(changedUnits(withNamedEntries({ ...before, files }), withNamedEntries(now)).keys())
}

/**
 * `beforeId()` is another one for every state the keeper began with, "" without one.
 * `busy()` says that the keeper is at it. `save()` writes the page.
 */
export function useUnits({ beforeId, busy, save }) {
  const creature = useStudioCreatureStore()
  const before = shallowRef(null)
  /** The pieces that are its doing, null while it is at it: then nobody else changes them. */
  const its = shallowRef(null)
  const taking = ref(false)

  async function load() {
    const [id, of] = [beforeId(), creature.name]
    if (!id || !of) return void (before.value = null)
    try {
      const [found, done] = await Promise.all([raiseAPI.before(of), busy() ? null : lastOf(of)])
      if (creature.name !== of) return
      its.value = done
      before.value = withNamedEntries(found)
    } catch {
      // Without it the page shows no change.
      before.value = null
    }
  }
  watch([beforeId, busy, () => creature.saved], load, { immediate: true })

  const changed = computed(() => {
    const all = changedUnits(before.value, creature.draft)
    return its.value ? new Map([...all].filter(([id]) => its.value.has(id))) : all
  })
  /** Those of "what it is made of", taken back together. */
  const parts = computed(() => [...changed.value.keys()].filter(isPartId))

  async function takeBack(ids) {
    if (taking.value || busy() || !before.value) return
    taking.value = true
    try {
      const of = creature.name
      const { config, prompts, files } = takenBack(ids, before.value, creature.draft)
      if (files.length) await raiseAPI.restore(of, files)
      if (creature.name !== of) return
      for (const [key, value] of Object.entries(config)) creature.patch(key, copy(value))
      for (const [file, text] of Object.entries(prompts)) creature.setPromptFile(file, text)
      if (creature.dirty) await save()
      else await load()
    } catch (err) {
      ElMessage.error(err?.message || String(err))
    } finally {
      taking.value = false
    }
  }

  return { before, changed, parts, taking, takeBack }
}
