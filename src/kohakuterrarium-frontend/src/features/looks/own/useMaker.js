/** A look in the making: what was chosen, what is wrong with it, and how it looks so far. */

import { computed, onBeforeUnmount, ref, shallowRef } from "vue"

import { looksAPI } from "@/features/looks/own/api"
import { drawnFrom, loadMade, madeLimits } from "@/features/looks/store/madeLooks"
import { apiErrorDetail } from "@/platform/api/apiErrors"

export const PARTS = ["still", "work", "wait", "idle", "sleep", "face"]
export const NEEDED = ["still"]
/** The name of the file of each part in a zip file. */
export const FILE_NAMES = {
  still: "still.png",
  work: "working.webp",
  wait: "waiting.webp",
  idle: "idle.webp",
  sleep: "sleeping.webp",
  face: "face.png",
}
const MEGA = 1024 * 1024

export function useMaker() {
  const draft = shallowRef(null)
  const look = shallowRef(null)
  // What is being read: "zip" or a part, "" for nothing.
  const reading = ref("")
  const zipFault = shallowRef(null)
  // Files that were too large to be sent, by part, an act by its file.
  const unsent = ref({})
  const error = ref("")
  const name = ref("")
  const keeping = ref(false)

  function show(answer) {
    draft.value = answer
    look.value?.forget()
    look.value = answer?.look ? drawnFrom(answer.look) : null
  }
  onBeforeUnmount(() => look.value?.forget())

  async function during(what, run) {
    if (reading.value) return
    reading.value = what
    error.value = ""
    try {
      await run()
    } catch (failed) {
      error.value = apiErrorDetail(failed)
    } finally {
      reading.value = ""
    }
  }
  const tooHeavy = (file, bytes, code) =>
    bytes && file.size > bytes ? { code, most: Math.floor(bytes / MEGA) } : null

  const takeZip = (file) =>
    during("zip", async () => {
      zipFault.value = tooHeavy(file, madeLimits()?.package_bytes, "zip_heavy")
      if (zipFault.value) return
      const answer = await looksAPI.begin(file)
      if (answer.fault) return (zipFault.value = answer.fault)
      unsent.value = {}
      show(answer)
      name.value ||= file.name.replace(/\.zip$/i, "").slice(0, madeLimits()?.name_chars)
    })

  const take = (part, file) =>
    during(part, async () => {
      zipFault.value = null
      const key = part === "act" ? `act:${file.name}` : part
      const { [key]: _, ...others } = unsent.value
      const fault = tooHeavy(file, madeLimits()?.picture_bytes, "heavy")
      unsent.value = fault ? { ...others, [key]: { file: file.name, fault } } : others
      if (fault) return
      const id = draft.value?.id || (await looksAPI.begin()).id
      show(await looksAPI.put(id, part, file))
    })

  /** Takes each file as an act, called as the file, until the server refuses one. */
  async function takeActs(files) {
    for (const file of files) {
      await take("act", file)
      if (error.value) return
    }
  }

  const drop = (part) =>
    during(part, async () => {
      if (unsent.value[part]) {
        const { [part]: _, ...others } = unsent.value
        unsent.value = others
      } else show(await looksAPI.drop(draft.value.id, part))
    })

  /** Keeps it; the id of the new look, or "" when that failed. */
  async function keep() {
    keeping.value = true
    error.value = ""
    try {
      const { id } = await looksAPI.keep(draft.value.id, name.value)
      await loadMade()
      return id
    } catch (failed) {
      error.value = apiErrorDetail(failed)
      return ""
    } finally {
      keeping.value = false
    }
  }

  const parts = computed(() => ({ ...draft.value?.parts, ...unsent.value }))
  /** The acts so far, as `[part, one]`. */
  const acts = computed(() => Object.entries(parts.value).filter(([part]) => !PARTS.includes(part)))
  const missing = computed(() => draft.value?.missing || NEEDED)
  const canKeep = computed(
    () => !missing.value.length && !!name.value.trim() && !reading.value && !keeping.value,
  )
  return {
    draft,
    look,
    parts,
    acts,
    missing,
    reading,
    zipFault,
    error,
    name,
    keeping,
    canKeep,
    takeZip,
    take,
    takeActs,
    drop,
    keep,
  }
}
