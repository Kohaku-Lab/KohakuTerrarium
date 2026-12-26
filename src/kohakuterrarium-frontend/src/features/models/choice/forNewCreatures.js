import { ref, toValue, watch } from "vue"

import { settingsAPI } from "@/platform/api/api"
import { useAuthStore } from "@/platform/hosts/auth"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * The model that new creatures start with, for a picker that can also keep its own for them.
 * `may()` says whether this account can. `selector` is the model with its options as the server
 * writes it, null while nobody could tell (`settled` once it was asked). `save` changes it and
 * `giveBack` brings back `before`, null where it was not changed here. It is read while `isOpen`
 * holds, and again when it changed elsewhere.
 */
export function useForNewCreatures(isOpen) {
  const auth = useAuthStore()
  const selector = ref(null)
  const before = ref(null)
  const settled = ref(false)
  let saves = 0
  const may = () => auth.mayChangeHost
  const reads = () => toValue(isOpen) && may()

  async function load() {
    const asked = saves
    try {
      const found = (await settingsAPI.getDefaultModel()).default_model || ""
      if (asked !== saves) return
      if (found !== selector.value) before.value = null
      selector.value = found
    } catch {
      /* It stays as it was known. */
    } finally {
      settled.value = true
    }
  }

  async function keep(model) {
    const { default_model: saved } = await settingsAPI.setDefaultModel(model)
    saves += 1
    return saved
  }

  async function save(model) {
    const was = selector.value
    selector.value = await keep(model)
    before.value = was
    return selector.value
  }

  async function giveBack() {
    selector.value = await keep(before.value)
    before.value = null
  }

  watch(reads, (now) => now && load(), { immediate: true })
  useServerChanged(() => (reads() ? ["settings"] : []), load)
  return { may, selector, before, settled, save, giveBack }
}
