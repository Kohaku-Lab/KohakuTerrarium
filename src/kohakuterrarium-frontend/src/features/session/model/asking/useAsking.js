import { computed, ref, watch } from "vue"

import { tabKeyFor } from "@/features/session/model/creatureKeys"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { terrariumAPI } from "@/platform/api/api"
import { useServerChanged } from "@/platform/ws/serverChanges/useServerChanged"

/**
 * Whether the creature `name()` of `session` asks before it changes something: `told` is
 * `{asks, whose, settings}` of the server, null while nothing is known or it cannot ask.
 * It is read again when the settings change and when the creature starts or stops working.
 */
export function useAsking(session, name) {
  const told = ref(null)
  const busy = ref(false)
  const error = ref("")
  const at = computed(() =>
    session.sessionId.value && name() ? `${session.sessionId.value}\n${name()}` : "",
  )
  const works = () =>
    !!session.chat.processingByTab?.[tabKeyFor(name(), session.chat._rootSourceName)]

  async function perform(call) {
    const place = at.value
    if (!place) return
    const found = await call(...place.split("\n"))
    if (place === at.value) told.value = found.asks === null ? null : found
  }

  const load = () => perform(terrariumAPI.getAsking).catch(() => {})

  /** `ask`, `free` or `settings`; whether it worked. */
  async function choose(choice) {
    if (busy.value) return false
    busy.value = true
    error.value = ""
    try {
      await perform((sid, creature) => terrariumAPI.setAsking(sid, creature, choice))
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
  watch(works, load)
  useServerChanged(["settings"], load)

  return { told, busy, error, load, choose }
}

/** The one of the three choices that holds; empty where the creature goes on as it began. */
export function chosenOf(told) {
  if (told?.whose === "settings") return "settings"
  if (told?.whose !== "here") return ""
  return told.asks ? "ask" : "free"
}

const WHOSE = {
  here: "asking.whoseHere",
  settings: "asking.whoseSettings",
  start: "asking.whoseStart",
}

/** The keys of the words for what holds now, and for whose choice that is. */
export function nowKeys(told) {
  return [told.asks ? "asking.first" : "asking.ahead", WHOSE[told.whose]]
}
