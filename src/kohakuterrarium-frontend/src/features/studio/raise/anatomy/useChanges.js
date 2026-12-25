/** What the last answer of the keeper changed in the creature that is open, and taking it back. */

import { computed, ref, shallowRef, watch } from "vue"
import { ElMessage } from "element-plus"

import { raiseAPI } from "@/features/studio/store/api"
import { changedParts, takenBack } from "@/features/studio/raise/anatomy/change"
import { useStudioCreatureStore, withNamedEntries } from "@/features/studio/store/creature"

/**
 * `beforeId()` is another one for every state the keeper began with, "" without one.
 * `save()` writes the page and answers whether that worked.
 */
export function useChanges(beforeId, save) {
  const creature = useStudioCreatureStore()
  const before = shallowRef(null)
  const busy = ref("")

  async function load() {
    const [id, of] = [beforeId(), creature.name]
    if (!id || !of) {
      before.value = null
      return
    }
    try {
      const found = await raiseAPI.before(of)
      if (creature.name === of) before.value = withNamedEntries(found)
    } catch {
      // Without it the parts are shown without what they were.
      before.value = null
    }
  }
  // The files that differ are others after every save.
  watch([beforeId, () => creature.saved], load, { immediate: true })

  const changes = computed(() => changedParts(before.value, creature.draft))

  /** Saved at once, unless the page holds other changes: then it waits with them. */
  async function takeBack(id) {
    if (busy.value || !before.value) return
    busy.value = id
    const apart = creature.dirty
    try {
      const { config, prompts, files } = takenBack(id, before.value, creature.draft)
      if (files.length) await raiseAPI.restore(creature.name, files)
      for (const [key, value] of config)
        creature.patch(key, value === undefined ? undefined : JSON.parse(JSON.stringify(value)))
      for (const [file, text] of prompts) creature.setPromptFile(file, text)
      if (creature.dirty && !apart) await save()
      else await load()
    } catch (err) {
      ElMessage.error(err?.message || String(err))
    } finally {
      busy.value = ""
    }
  }

  return { before, changes, busy, takeBack }
}
