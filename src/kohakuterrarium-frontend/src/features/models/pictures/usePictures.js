import { computed, ref, watch } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"
import { terrariumAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/** The value of `last_pictures` with which the creature says it itself. */
export const CREATURE_DECIDES = -1

/**
 * Which model draws for the creature `name()` of the session `sid()`: `told` is what the
 * server says of it, null while nothing is known or the creature has no tool for pictures.
 */
export function usePictures(sid, name) {
  const told = ref(null)
  const busy = ref(false)
  const error = ref("")
  const at = computed(() => (sid() && name() ? `${sid()}\n${name()}` : ""))

  async function perform(call) {
    const place = at.value
    if (!place) return
    const found = await call(...place.split("\n"))
    if (place === at.value) told.value = found.has ? found : null
  }

  const load = () => perform(terrariumAPI.getPictures).catch(() => {})

  /** Set `model` or `last_pictures`, null to follow the settings; whether it worked. */
  async function choose(changes) {
    if (busy.value) return false
    busy.value = true
    error.value = ""
    try {
      await perform((id, creature) => terrariumAPI.setPictures(id, creature, changes))
      return true
    } catch (err) {
      error.value = apiErrorDetail(err)
      return false
    } finally {
      busy.value = false
    }
  }

  watch(
    at,
    () => {
      told.value = null
      error.value = ""
      load()
    },
    { immediate: true },
  )
  useServerChanged(["settings", "packages"], load)

  return { told, busy, error, load, choose }
}

const WHOSE = {
  here: "pictureModel.whoseHere",
  creature: "pictureModel.whoseCreature",
  settings: "pictureModel.whoseSettings",
  nobody: "pictureModel.whoseNobody",
}

/** Whose choice the model of a creature is. */
export const whoseWords = (told, t) => t(WHOSE[told.whose])

/** What holds for a creature in one line: the model, and whose choice it is; or that there is none. */
export const pictureWords = (told, t) =>
  told.name ? `${told.name} · ${whoseWords(told, t)}` : t("pictureModel.nothing")

/** `count` of the last pictures, in words. */
export function lastWords(count, t) {
  if (count === CREATURE_DECIDES) return t("pictureModel.creatureDecides")
  return count ? String(count) : t("pictureModel.noneOfThem")
}
