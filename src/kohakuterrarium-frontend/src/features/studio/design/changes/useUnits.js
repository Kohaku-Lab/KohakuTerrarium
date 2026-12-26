/** What the last answer of the keeper changed in the creature that is open, and taking it back. */

import { computed, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { isStillThere, withoutIts } from "@/features/studio/design/changes/keepers"
import { changedUnits, isPartId, takenBack } from "@/features/studio/design/changes/units"
import { raiseAPI } from "@/features/studio/store/api"
import { useStudioCreatureStore, withNamedEntries } from "@/features/studio/store/creature"

const copy = (value) => (value === undefined ? undefined : JSON.parse(JSON.stringify(value)))

/** The last generation of the keeper as `{ ids, config, prompts, files }`, `ids` being what it changed; null without one. */
async function lastOf(at) {
  const { generations } = await raiseAPI.generations(at)
  const last = generations.find((one) => one.by === "keeper")
  if (!last) return null
  const { before, now, files } = await raiseAPI.changes(at, last.id)
  const made = withNamedEntries(now)
  return {
    ...made,
    files,
    ids: new Set(changedUnits(withNamedEntries({ ...before, files }), made).keys()),
  }
}

/**
 * `name()` is what `raiseAPI` calls the creature. `beforeId()` is another one for every state the keeper began with, "" without one.
 * `busy()` says that the keeper is at it. `save()` writes the page.
 */
export function useUnits({ name, beforeId, busy, save }) {
  const creature = useStudioCreatureStore()
  const before = shallowRef(null)
  /** What it left, null while it is at it: then nobody else changes anything. */
  const its = shallowRef(null)
  const taking = ref(false)

  let asked = 0
  async function load() {
    const mine = ++asked
    const [id, of] = [beforeId(), creature.name]
    if (!id || !of) return void (before.value = null)
    try {
      const at = name()
      const [found, done] = await Promise.all([raiseAPI.before(at), busy() ? null : lastOf(at)])
      if (mine !== asked || creature.name !== of) return
      its.value = done
      // One that was not in the team yet is new as a whole.
      before.value = Object.keys(found.config).length ? withNamedEntries(found) : null
    } catch {
      // Without it the page shows no change.
      if (mine === asked) before.value = null
    }
  }
  watch([beforeId, busy, () => creature.saved], load, { immediate: true })

  const changed = computed(() => {
    const all = changedUnits(before.value, creature.draft)
    const made = its.value
    if (!made) return all
    return new Map(
      [...all].filter(
        ([id]) => made.ids.has(id) && isStillThere(id, before.value, made, creature.draft),
      ),
    )
  })
  /** Those of "what it is made of", taken back together. */
  const parts = computed(() => [...changed.value.keys()].filter(isPartId))

  async function takeBack(ids) {
    if (taking.value || busy() || !before.value) return
    taking.value = true
    try {
      const of = creature.name
      const { config, prompts, files } = takenBack(
        ids,
        before.value,
        creature.draft,
        (text, file) =>
          its.value
            ? withoutIts(text, its.value.prompts?.[file], creature.draft.prompts?.[file])
            : text,
      )
      if (files.length) await raiseAPI.restore(name(), files)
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

  return { before, its, changed, parts, taking, takeBack }
}
